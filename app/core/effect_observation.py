"""Pós-condições locais somente leitura; não comprovam efeitos remotos."""
from datetime import datetime
import hashlib


class EffectObserver:
    from core.effect_contracts import ACTION_CONTRACTS
    ACTIONS = frozenset({'web_goto', 'web_new_tab', 'web_type', 'close_app', 'uia_type'} | set(ACTION_CONTRACTS))
    def __init__(self, engine):
        self.engine = engine

    def persistent_target(self, action, params, before):
        """Identidade nativa serializável; conteúdo esperado é armazenado somente como hash."""
        if before is None or action not in ('uia_type', 'close_app'):
            return None
        if action == 'uia_type' and ('value' not in before or before['value'] == params.get('text')):
            return None
        try:
            import psutil
            value = {'version': 1, 'action': action, 'window': before['window'], 'pid': before['pid'],
                     'process_started': psutil.Process(before['pid']).create_time()}
            if action == 'uia_type':
                value.update(runtime_id=list(before['runtime_id']),
                             value_sha256=hashlib.sha256(params['text'].encode()).hexdigest())
            return value
        except Exception:
            return None

    @staticmethod
    def reconcile_target(target):
        """Somente observa. Não foca, clica, digita, envia ou repete o efeito."""
        from math import isfinite
        if (not isinstance(target, dict) or target.get('version') != 1
                or type(target.get('window')) is not int or target['window'] <= 0
                or type(target.get('pid')) is not int or target['pid'] <= 0
                or type(target.get('process_started')) not in (int, float)
                or not isfinite(target['process_started']) or target['process_started'] <= 0):
            return False
        try:
            import ctypes
            from ctypes import wintypes
            import psutil
            user = ctypes.windll.user32
            user.IsWindow.argtypes = [wintypes.HWND]
            exists = bool(user.IsWindow(target['window']))
            if target.get('action') == 'close_app':
                return not exists
            if target.get('action') != 'uia_type' or not exists:
                return False
            if psutil.Process(target['pid']).create_time() != target['process_started']:
                return False
            from pywinauto import Application
            app = Application(backend='uia').connect(handle=target['window'], timeout=2)
            window = app.window(handle=target['window'])
            if window.process_id() != target['pid']:
                return False
            edits = [edit for edit in window.descendants(control_type='Edit')[:64]
                     if list(edit.element_info.element.GetRuntimeId()) == target['runtime_id']]
            if len(edits) != 1 or edits[0].element_info.element.CurrentIsPassword:
                return False
            value = edits[0].iface_value.CurrentValue
            return hashlib.sha256(value.encode()).hexdigest() == target.get('value_sha256')
        except Exception:
            return False

    def capture(self, action, params):
        """O host captura a prova; planos e handlers não a fornecem."""
        try:
            if params.get('postcondition') is not None:
                from core.effect_contracts import PostconditionObserver
                return {'postcondition': PostconditionObserver(self.engine).capture(action, params)}
            if action == 'uia_type':
                driver = self.engine.il.uia
                connected = driver.connect_app(params.get('app_name', ''))
                if not connected.get('success'):
                    return None
                window = connected['app'].top_window()
                field = str(params.get('field') or '').casefold()
                if not field:
                    return None
                candidates = [edit for edit in window.descendants(control_type='Edit')[:64]
                              if edit.is_visible() and edit.window_text().casefold() == field]
                if len(candidates) != 1:
                    return None
                edit = candidates[0]
                raw = edit.element_info.element
                if raw.CurrentIsPassword:
                    return None
                return {'window': int(window.handle), 'pid': int(window.process_id()),
                        'edit': edit, 'runtime_id': tuple(raw.GetRuntimeId()),
                        'value': edit.iface_value.CurrentValue}
            if action in ('web_goto', 'web_new_tab', 'web_type'):
                page = self.engine.browser.page
                if page is None or page.is_closed():
                    return {'page': None, 'url': ''}
                value = {'page': page, 'url': page.url}
                if action == 'web_type':
                    field = params.get('field')
                    if not isinstance(field, str) or not field:
                        return None
                    locator = page.locator(field)
                    if locator.count() != 1:
                        return None
                    value.update(field=locator, value=locator.input_value(timeout=1000))
                return value
            if action == 'close_app':
                import ctypes
                from ctypes import wintypes
                user = ctypes.windll.user32
                user.GetForegroundWindow.restype = wintypes.HWND
                user.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
                user.GetWindowTextLengthW.argtypes = [wintypes.HWND]
                user.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
                hwnd = user.GetForegroundWindow()
                pid = wintypes.DWORD()
                user.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
                title = ctypes.create_unicode_buffer(user.GetWindowTextLengthW(hwnd) + 1)
                user.GetWindowTextW(hwnd, title, len(title))
                app = str(params.get('app_name') or '').strip().lower()
                if hwnd and pid.value and app and app in title.value.lower():
                    return {'window': int(hwnd), 'pid': pid.value}
        except Exception:
            return None
        return None

    def check(self, action, params, before):
        if params.get('postcondition') is not None:
            from core.effect_contracts import PostconditionObserver
            return PostconditionObserver(self.engine).check(action, params, (before or {}).get('postcondition'))
        if before is None:
            return None
        ok, method = False, ''
        try:
            if action == 'uia_type':
                raw = before['edit'].element_info.element
                ok = (tuple(raw.GetRuntimeId()) == before['runtime_id']
                      and int(raw.CurrentProcessId) == before['pid'] and not raw.CurrentIsPassword
                      and before['edit'].iface_value.CurrentValue == params.get('text'))
                method = 'uia_exact_edit_value_and_identity'
            elif action in ('web_goto', 'web_new_tab'):
                page = self.engine.browser.page
                expected = params.get('url', 'about:blank' if action == 'web_new_tab' else '')
                if action == 'web_goto' and expected and not expected.startswith('http'):
                    expected = 'https://' + expected
                ok = bool(page and not page.is_closed() and page.url == expected)
                if action == 'web_new_tab':
                    ok = ok and page is not before['page']
                elif before['page'] is not None:
                    ok = ok and page is before['page']
                method = 'browser_exact_page_url'
            elif action == 'web_type':
                page = self.engine.browser.page
                ok = (page is before['page'] and not page.is_closed() and page.url == before['url']
                      and before['field'].input_value(timeout=1000) == params.get('text'))
                method = 'browser_exact_field_value'
            elif action == 'close_app':
                import ctypes
                from ctypes import wintypes
                ctypes.windll.user32.IsWindow.argtypes = [wintypes.HWND]
                ok = not bool(ctypes.windll.user32.IsWindow(before['window']))
                method = 'bound_window_absent'
            else:
                return None
        except Exception:
            method = method or 'observer_unavailable'
        resource = str(before.get('window') or params.get('url') or before.get('url') or '')
        return {'action': action, 'resource': hashlib.sha256(resource.encode()).hexdigest(),
                'method': method, 'ok': bool(ok), 'version': 'effect-observer-v1',
                'at': datetime.now().isoformat(timespec='seconds'),
                'observed': 'Pós-condição local conferida' if ok else 'Pós-condição local não comprovada',
                'scope': 'estado local; não comprova efeito remoto nem objetivo integral'}
