"""Abre o app de verdade (desktop/web_host.py) sem janela na tela, captura as telas e sai.

Valida o caminho completo do app oficial: Qt + QtWebEngine + interface React + servidor local + nucleo.
Para cada tela pedida, navega pela barra lateral (clique simulado no DOM), espera e salva um PNG.
Imprime um JSON com o resultado, os erros de console da interface e onde ficaram as imagens.

Uso: python app/scripts/snapshot_web_ui.py [pasta_saida] [--screens task,history,...]
Nao chama o modelo: usa uma chave falsa se nao houver ANTHROPIC_API_KEY.
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
from pathlib import Path

APP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP))
os.chdir(APP)
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QTWEBENGINE_CHROMIUM_FLAGS", "--disable-gpu --disable-logging --log-level=3")
os.environ.setdefault("ANTHROPIC_API_KEY", "sk-ant-snapshot-not-a-real-key")

LABELS = {"task": "Nova conversa", "history": "Histórico", "activity": "Atividade", "brain": "Cérebro",
          "journal": "Diário", "library": "Biblioteca", "lab": "AI Research Lab",
          "settings": "Configurações"}


def main() -> int:
    out = Path(sys.argv[1]) if len(sys.argv) > 1 and not sys.argv[1].startswith("--") else Path(tempfile.mkdtemp(prefix="caix-ui-"))
    screens = list(LABELS)
    if "--screens" in sys.argv:
        screens = sys.argv[sys.argv.index("--screens") + 1].split(",")
    out.mkdir(parents=True, exist_ok=True)
    read_resume_probe = "--read-resume" in sys.argv
    workbook_probe = "--workbook-recovery" in sys.argv
    artifact_probe = "--artifact-delivery" in sys.argv
    completion_probe = '--completion' in sys.argv

    from PySide6.QtCore import QTimer
    from PySide6.QtWidgets import QApplication
    from desktop import instance, web_host
    # Instancia propria: com o app aberto, a captura nao cai na regra de "um app so" (nem traz a janela dele)
    instance.SERVER_NAME = f"creative-aix-snapshot-{os.getpid()}"
    instance.notify_running.__defaults__ = (instance.SERVER_NAME,)
    original_server = instance.InstanceServer
    instance.InstanceServer = lambda on_show, parent=None: original_server(on_show, name=instance.SERVER_NAME, parent=parent)

    console: list[str] = []
    original_console = web_host.Page.javaScriptConsoleMessage

    def capture_console(self, level, message, line, source):
        console.append(f"{source.rsplit('/', 1)[-1]}:{line} {message}")
        original_console(self, level, message, line, source)
    web_host.Page.javaScriptConsoleMessage = capture_console

    report = {"ok": False, "out": str(out), "shots": [], "missing": [], "console": console}
    original_exec = QApplication.exec

    def exec_with_probe(app):
        views = [w for w in app.topLevelWidgets() if w.__class__.__name__ == "QWebEngineView"]
        main_view = next((v for v in views if v.windowTitle() == "Creative AIx"), None)
        mini_view = next((v for v in views if v is not main_view), None)
        queue = list(screens)

        def shoot(name, view):
            path = out / f"{name}.png"
            if view.grab().save(str(path)):
                report["shots"].append(str(path))
            else:
                report["missing"].append(name)

        def next_screen():
            if not queue:
                if mini_view is not None:
                    mini_view.resize(380, 520)
                    mini_view.show()
                    QTimer.singleShot(1500, lambda: (shoot("mini", mini_view), finish()))
                else:
                    finish()
                return
            name = queue.pop(0)
            label = LABELS[name]
            js = ("(() => { const b = [...document.querySelectorAll('nav button')].find(x => x.textContent.trim().startsWith(%s));"
                  " if (b) b.click(); return !!b; })()") % json.dumps(label)
            def navigated(found):
                if not found:
                    report["missing"].append(name)
                    QTimer.singleShot(0, next_screen)
                    return
                QTimer.singleShot(1000, lambda: (shoot(name, main_view), next_screen()))

            main_view.page().runJavaScript(js, 0, navigated)

        def enter_app():
            # A abertura (Splash) fica na frente ate uma tecla: captura e entra
            shoot("splash", main_view)
            main_view.page().runJavaScript("window.dispatchEvent(new KeyboardEvent('keydown', {key: 'Enter'}))", 0,
                                           lambda _r: QTimer.singleShot(900, check_connected))

        def check_connected():
            main_view.page().runJavaScript(
                "document.body.innerText.includes('Conectando ao núcleo') ? 'connecting' : 'open'", 0,
                connected)

        def connected(state):
            if state != "open":
                QTimer.singleShot(450, check_connected)
                return
            report["core"] = state
            if completion_probe:
                from scripts.native_completion_probe import start
                start(main_view, out.parent, report, next_screen)
            elif artifact_probe:
                from scripts.native_artifact_probe import start
                start(main_view, out.parent, report, next_screen)
            elif read_resume_probe or workbook_probe:
                from scripts.native_read_resume_probe import start
                start(main_view, out.parent, report, next_screen, workbook=workbook_probe)
            else:
                next_screen()

        def finish():
            report["ok"] = (bool(report["shots"]) and not report["missing"] and report.get("core") == "open"
                            and (not (read_resume_probe and not workbook_probe) or report.get("read_resume") == "completed")
                            and (not workbook_probe or report.get("workbook_recovery") == "completed")
                            and (not artifact_probe or report.get("artifact_delivery") == "completed"))
            report['ok'] = report['ok'] and (not completion_probe or report.get('completion') == 'completed')
            (out / "result.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf8")
            print(json.dumps(report, ensure_ascii=False, indent=2))
            app.quit()

        main_view.resize(1600, 960)
        QTimer.singleShot(9000, enter_app)       # o nucleo fica pronto em ~5 s; a abertura entra com a tecla
        QTimer.singleShot(120000, lambda: (print(json.dumps({**report, "error": "timeout"})), app.quit()))
        return original_exec()

    QApplication.exec = exec_with_probe
    code = web_host.run()
    sys.stdout.flush()
    os._exit(0 if report["ok"] else (code or 1))


if __name__ == "__main__":
    main()
