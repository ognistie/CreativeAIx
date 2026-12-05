"""Sondas nativas em recursos próprios e ocultos, sem rede, modelos ou downloads."""
import argparse
import ctypes
from ctypes import wintypes
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from core.effect_observation import EffectObserver


def probe():
    results = {}
    if sys.platform == 'win32':
        user = ctypes.windll.user32
        user.CreateWindowExW.restype = wintypes.HWND
        user.CreateWindowExW.argtypes = [wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR,
            wintypes.DWORD, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
            wintypes.HWND, wintypes.HMENU, wintypes.HINSTANCE, ctypes.c_void_p]
        user.DestroyWindow.argtypes = [wintypes.HWND]
        user.IsWindow.argtypes = [wintypes.HWND]
        hwnd = user.CreateWindowExW(0, 'STATIC', 'CreativeAIx isolated observer fixture', 0,
                                   0, 0, 16, 16, None, None, None, None)
        if not hwnd:
            raise OSError('Não foi possível criar a janela oculta de teste.')
        observer = EffectObserver(None)
        before = {'window': int(hwnd)}
        try:
            present = observer.check('close_app', {}, before)
            user.DestroyWindow(hwnd)
            absent = observer.check('close_app', {}, before)
            import psutil
            target = {'version': 1, 'action': 'close_app', 'window': int(hwnd),
                      'pid': os.getpid(), 'process_started': psutil.Process().create_time()}
            recovered = EffectObserver.reconcile_target(target)
            results['desktop_window'] = {'passed': not present['ok'] and absent['ok'] and recovered,
                'durable_reconciliation_passed': recovered,
                'scope': 'janela própria oculta; sem executar piloto nem fechar aplicativo do usuário'}
        finally:
            if user.IsWindow(hwnd):
                user.DestroyWindow(hwnd)
    else:
        results['desktop_window'] = {'passed': False, 'blocked': 'Windows necessário'}
    try:
        from playwright.sync_api import sync_playwright
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(headless=True)
            try:
                context = browser.new_context()
                def fixture_route(route):
                    if route.request.url.startswith('http://fixture.invalid/'):
                        return route.fulfill(status=200, content_type='text/html',
                                             body='<title>Fixture</title><input id="editor" value="anterior">')
                    return route.abort()
                context.route('**/*', fixture_route)
                page = context.new_page()
                page.set_content('<input id="editor" value="anterior">')
                from core.automation import AutomationEngine
                from core.run_context import RunContext
                from core.task_ledger import TaskLedger
                engine = AutomationEngine(headless=True)
                engine.browser.page, engine.browser.browser, engine.browser._started = page, browser, True
                engine.current_agent, engine.authorized_task = 'WEB', 'Digite novo no editor da fixture e abra uma nova aba'
                engine.effect_scope, engine.effect_session = 'native-browser-fixture', 'fixture'
                engine.confirm_effect = lambda _question: False
                observer = EffectObserver(engine)
                before = observer.capture('web_type', {'field': '#editor'})
                wrong = observer.check('web_type', {'text': 'novo'}, before)
                with TemporaryDirectory(prefix='caix-browser-observer-') as temporary:
                    ledger = TaskLedger(Path(temporary) / 'ledger')
                    ledger.begin('native-browser-fixture', engine.authorized_task, session_id='fixture')
                    run = RunContext(engine.authorized_task, lambda: False, max_actions=5)
                    run.effect_observer = observer
                    with patch.dict(os.environ, {'CREATIVE_AIX_ACTION_LOG': str(Path(temporary) / 'actions.jsonl')}), \
                         patch('core.task_ledger.get_ledger', return_value=ledger):
                        typed = run.execute_step('WEB', 'web_type', {'field': '#editor', 'text': 'novo'},
                            lambda p: engine.execute('web_type', p),
                            authorize_patch=lambda _: False, allow_directory=lambda _: False)
                        navigated = run.execute_step('WEB', 'web_goto', {'url': 'http://fixture.invalid/page'},
                            lambda p: engine.execute('web_goto', p),
                            authorize_patch=lambda _: False, allow_directory=lambda _: False)
                # Navegação mudou o documento. Nova captura para a conferência do valor local.
                before = observer.capture('web_type', {'field': '#editor'})
                page.locator('#editor').fill('novo')
                matched = observer.check('web_type', {'text': 'novo'}, before)
                before_tab = observer.capture('web_new_tab', {})
                same_tab = observer.check('web_new_tab', {}, before_tab)
                engine.browser.page = context.new_page()
                new_tab = observer.check('web_new_tab', {}, before_tab)
                results['browser'] = {'passed': not wrong['ok'] and matched['ok'] and not same_tab['ok'] and new_tab['ok']
                    and typed.get('verified') is True and navigated.get('verified') is True,
                    'runtime_typing_verified': typed.get('verified'), 'runtime_navigation_verified': navigated.get('verified'),
                    'scope': 'Chromium real e executor/políticas reais; HTTP interceptado localmente; não valida contas externas'}
            finally:
                browser.close()
    except Exception as error:
        results['browser'] = {'passed': False, 'blocked': type(error).__name__,
                              'scope': 'não baixa navegador; componente indisponível ou falha da sonda'}
    return {'schema': 1, 'paid_calls': 0, 'results': results,
            'passed': all(row['passed'] for row in results.values()), 'production_ready': False}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    report = probe()
    args.output.write_text(json.dumps(report, indent=2), encoding='utf-8')
    print(json.dumps(report))
    raise SystemExit(0 if report['passed'] else 1)
