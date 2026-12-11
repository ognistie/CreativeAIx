"""Ensaio da conversa, registro, cartão e cópia em perfil sintético do Qt."""
import json
from pathlib import Path
from time import monotonic
from unittest.mock import patch
import math


def target_painted(image, geometry):
    """O papel de parede colorido não comprova que o botão foi pintado na captura."""
    keys = ('left', 'top', 'width', 'height', 'viewport_width', 'viewport_height')
    if (not isinstance(geometry, dict) or image.isNull() or any(
            type(geometry.get(key)) not in (int, float) or not math.isfinite(geometry[key]) for key in keys)):
        return False
    if min(geometry[key] for key in ('width', 'height', 'viewport_width', 'viewport_height')) <= 0:
        return False
    sx, sy = image.width() / geometry['viewport_width'], image.height() / geometry['viewport_height']
    left, top = max(0, int(geometry['left'] * sx)), max(0, int(geometry['top'] * sy))
    right = min(image.width(), int((geometry['left'] + geometry['width']) * sx))
    bottom = min(image.height(), int((geometry['top'] + geometry['height']) * sy))
    if right <= left or bottom <= top:
        return False
    bright, low, high = 0, 255, 0
    for y in range(top, bottom):
        for x in range(left, right):
            color = image.pixelColor(x, y)
            luminance = (color.red() * 299 + color.green() * 587 + color.blue() * 114) // 1000
            bright += luminance >= 140
            low, high = min(low, luminance), max(high, luminance)
    return bright >= max(12, (right - left) * (bottom - top) // 300) and high - low >= 80


def start(view, root, report, finish):
    from PySide6.QtCore import QTimer
    from desktop import history_store, web_host
    from core.document_artifact import resolve_artifact

    if not root.name.startswith('caix-native-'):
        report['artifact_delivery'] = 'invalid_fixture'
        finish()
        return
    source = root / 'source-fixture'
    source.mkdir()
    (source / 'agent.py').write_text('class Maestro:\n    def execute(self):\n        return 42\n', encoding='utf8')
    task = f'Analise o código da pasta "{source}" e gere um PDF na conversa'
    copy = root / 'copy.pdf'
    opened = []
    patches = [patch.object(web_host.QDesktopServices, 'openUrl', lambda url: opened.append(url.toLocalFile()) or True),
               patch.object(web_host.QFileDialog, 'getSaveFileName', return_value=(str(copy), 'PDF (*.pdf)'))]
    for item in patches:
        item.start()
    deadline = monotonic() + 65
    page = view.page()

    def done(state):
        report['artifact_delivery'] = state
        for item in reversed(patches):
            item.stop()
        finish()

    def poll(check, ready, label):
        if monotonic() >= deadline:
            done('timeout_' + label)
            return
        value = check()
        if value:
            ready(value)
        else:
            QTimer.singleShot(200, lambda: poll(check, ready, label))

    def entry():
        return next((row for row in history_store.list_all() if row.get('task') == task
                     and (row.get('artifacts') or {}).get('documents')), None)

    def completed(row):
        record, = row['artifacts']['documents']
        try:
            actual = resolve_artifact(record['artifact_id'], row['session_id'])
        except Exception:
            done('invalid_registry')
            return
        if row.get('success') or row.get('goal_verified'):
            done('false_full_success')
            return
        if row.get('outcome') != 'partial' or (row.get('runtime') or {}).get('false_successes', 0):
            done('source_verification_failed')
            return
        report['source_outcome'] = 'partial'
        def click(label, callback):
            # So clica no que a pessoa ve: a tela de abertura deixa o app "invisible" com os botoes no DOM
            js = '''(() => { if (document.querySelector('[role="dialog"][data-phase]')) return false;
                const b = [...document.querySelectorAll('button')].find(
                b => b.getAttribute('aria-label') === %s);
                if (!b || b.disabled || !b.offsetParent || !b.checkVisibility({visibilityProperty: true})) return false;
                const r = b.getBoundingClientRect(); if (r.width < 1 || r.height < 1) return false;
                b.scrollIntoView({block: 'center'}); b.click(); return true; })()''' % json.dumps(label)
            def result(found):
                if found:
                    callback()
                elif monotonic() < deadline:
                    QTimer.singleShot(200, lambda: click(label, callback))
                else:
                    done('missing_button')
            page.runJavaScript(js, 0, result)
        def saved(_):
            report['artifact_receipt'] = {key: record[key] for key in ('artifact_id', 'mime', 'size', 'sha256')}
            same_target = len(opened) == 1 and Path(opened[0]).samefile(actual)
            same_content = copy.read_bytes() == actual.read_bytes()
            report['artifact_actions'] = {'open_target_verified': same_target, 'saved_copy_verified': same_content}
            if not same_target or not same_content:
                done('content_mismatch')
            elif not report.get('artifact_card_visible'):
                done('card_not_visible')
            else:
                report['artifact_reload_verified'] = True
                done('completed')
        visible_card = '''(() => { if (document.querySelector('[role="dialog"][data-phase]')) return null;
            const b = [...document.querySelectorAll('button')].find(b => b.getAttribute('aria-label') === %s);
            if (!b || !b.offsetParent || !b.checkVisibility({visibilityProperty: true})) return null;
            b.scrollIntoView({block: 'center'}); const r = b.getBoundingClientRect();
            if (!(r.width > 0 && r.height > 0 && r.bottom > 0 && r.top < innerHeight)) return null;
            return JSON.stringify({left:r.left, top:r.top, width:r.width, height:r.height,
                    viewport_width:innerWidth, viewport_height:innerHeight}); })()''' % json.dumps('Abrir ' + record['name'])

        def capture_card(attempts=0):
            def seen(visible, grabs=0):
                if visible:
                    image = view.grab().toImage()
                    if not target_painted(image, visible):
                        if grabs < 15 and monotonic() < deadline:
                            view.update()
                            QTimer.singleShot(400, lambda: seen(visible, grabs + 1))
                        else:
                            done('card_not_painted')
                        return
                    report['artifact_card_visible'] = True
                    report['artifact_card_pixels_verified'] = True
                    screenshot = root / 'shots/artifact-card.png'
                    if image.save(str(screenshot)):
                        report['shots'].append(str(screenshot))
                    click('Abrir ' + record['name'], lambda: poll(lambda: opened, lambda _: click(
                        'Salvar cópia de ' + record['name'], lambda: poll(lambda: copy.exists(), saved, 'copy')), 'open'))
                elif monotonic() < deadline:
                    if attempts % 5 == 0:        # dispensa a abertura como a pessoa faria (qualquer tecla)
                        page.runJavaScript("window.dispatchEvent(new KeyboardEvent('keydown', {key: 'Enter'}))")
                    QTimer.singleShot(300, lambda: capture_card(attempts + 1))
                else:
                    done('card_not_visible')
            def checked(value):
                try:
                    geometry = json.loads(value) if isinstance(value, str) and value else None
                except ValueError:
                    geometry = None
                if geometry:
                    QTimer.singleShot(400, lambda: seen(geometry))
                else:
                    seen(None)
            page.runJavaScript(visible_card, 0, checked)

        def after_reload():
            capture_card()
        page.runJavaScript('location.reload()', 0, lambda _: QTimer.singleShot(1600, after_reload))

    js = '''(() => { const t = document.querySelector('textarea[aria-label="Pedido"]');
        if (!t) return false;
        Object.getOwnPropertyDescriptor(HTMLTextAreaElement.prototype, "value").set.call(t, %s);
        t.dispatchEvent(new Event('input', { bubbles: true })); return true; })()''' % json.dumps(task)
    def typed(found):
        if not found:
            done('missing_composer')
            return
        QTimer.singleShot(250, lambda: page.runJavaScript(
            'document.querySelector("button[aria-label=\\"Enviar pedido\\"]")?.click()', 0,
            lambda _: poll(entry, completed, 'task')))
    page.runJavaScript(js, 0, typed)
