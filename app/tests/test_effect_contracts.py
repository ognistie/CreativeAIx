"""Critérios explícitos: transição real, identidade e falha fechada fora do handler."""
import hashlib
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from core.effect_contracts import ACTION_CONTRACTS, PostconditionObserver, validate_contract
from core.effect_observation import EffectObserver
from core.run_context import RunContext


class EffectContractTests(unittest.TestCase):
    def uia(self):
        raw = Mock(CurrentIsPassword=False, CurrentProcessId=42)
        raw.GetRuntimeId.return_value = (1, 2)
        edit = Mock()
        edit.element_info.element = raw
        edit.is_visible.return_value = True
        edit.window_text.return_value = 'Campo'
        edit.iface_value.CurrentValue = 'anterior'
        edit.top_level_parent.return_value.handle = 77
        window = Mock(handle=77)
        window.process_id.return_value = 42
        window.descendants.return_value = [edit]
        app = Mock()
        app.top_window.return_value = window
        driver = Mock()
        driver.connect_app.return_value = {'success': True, 'app': app}
        return SimpleNamespace(il=SimpleNamespace(uia=driver)), edit, window

    def test_all_native_action_contracts_require_change_and_original_target(self):
        for action, kinds in ACTION_CONTRACTS.items():
            if 'uia' not in kinds:
                continue
            with self.subTest(action=action):
                engine, edit, window = self.uia()
                observer = EffectObserver(engine)
                params = {'postcondition': {'kind': 'uia', 'app_name': 'fixture', 'control': 'Campo',
                                           'property': 'value', 'expected': 'novo'}}
                before = observer.capture(action, params)
                self.assertFalse(observer.check(action, params, before)['ok'])
                edit.iface_value.CurrentValue = 'novo'
                self.assertTrue(observer.check(action, params, before)['ok'])
                edit.top_level_parent.return_value.handle = 88
                self.assertFalse(observer.check(action, params, before)['ok'])
                edit.top_level_parent.return_value.handle = 77
                edit.element_info.element.GetRuntimeId.return_value = (2, 1)
                self.assertFalse(observer.check(action, params, before)['ok'])
                window.descendants.return_value = [edit, edit]
                self.assertIsNone(observer.capture(action, params))

    def test_native_idempotent_value_and_password_cannot_prove_effect(self):
        engine, edit, _ = self.uia()
        params = {'postcondition': {'kind': 'uia', 'app_name': 'fixture', 'control': 'Campo',
                                   'property': 'value', 'expected': 'anterior'}}
        observer = EffectObserver(engine)
        before = observer.capture('type_text', params)
        self.assertFalse(observer.check('type_text', params, before)['ok'])
        edit.element_info.element.CurrentIsPassword = True
        self.assertIsNone(observer.capture('type_text', params))

    def test_files_require_scoped_changed_stable_bytes(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / 'fixture.txt'
            path.write_text('anterior', encoding='utf-8')
            spec = {'kind': 'files', 'files': [{'path': str(path),
                    'sha256': hashlib.sha256(b'novo').hexdigest()}]}
            params = {'postcondition': spec}
            engine = SimpleNamespace(authorized_task=f'Na pasta "{folder}", altere fixture.txt')
            observer = PostconditionObserver(engine)
            before = observer.capture('ext_code_task', params)
            self.assertFalse(observer.check('ext_code_task', params, before)['ok'])
            path.write_text('novo', encoding='utf-8')
            self.assertTrue(observer.check('ext_code_task', params, before)['ok'])
            before = observer.capture('ext_code_task', params)
            self.assertFalse(observer.check('ext_code_task', params, before)['ok'])
            engine.authorized_task = 'pedido sem caminho'
            with self.assertRaises(ValueError):
                observer.capture('ext_code_task', params)

    def test_invalid_or_unavailable_contract_blocks_before_dispatch(self):
        for params in ({'postcondition': {'kind': 'execute', 'code': 'anything'}},
                       {'postcondition': {'kind': 'dom', 'selector': '#field', 'property': 'value', 'expected': 'x'}}):
            run = RunContext('fixture', lambda: False)
            dispatch = Mock()
            result = run.execute_step('WEB', 'web_click', params, dispatch,
                                      authorize_patch=lambda _: False, allow_directory=lambda _: False)
            self.assertFalse(result['success'])
            self.assertFalse(result['effect_started'])
            dispatch.assert_not_called()

    def test_contract_validation_rejects_unknown_fields_and_wrong_types(self):
        for spec in ({'kind': 'url', 'expected': 'https://user:secret@example.com/'},
                     {'kind': 'dom', 'selector': '#x', 'property': 'checked', 'expected': 1},
                     {'kind': 'dom', 'selector': '#x', 'property': 'value', 'expected': 'x', 'code': 'x'}):
            with self.assertRaises(ValueError):
                validate_contract('web_click', {'postcondition': spec})

    def test_plan_validator_rejects_contract_before_handler(self):
        from core.plan_validator import validate_steps
        checked = validate_steps('WEB', {'task': 'clique'}, [
            {'action': 'web_click', 'params': {'postcondition': {'kind': 'unknown'}}}], 'clique')
        self.assertFalse(checked.approved)

    def test_window_actions_require_unique_new_window_of_expected_process(self):
        for action in ('open_app',):
            observer = PostconditionObserver(None)
            params = {'postcondition': {'kind': 'window', 'app_name': 'notepad'}}
            with patch('core.automation._app_windows', return_value=[11]) as windows, \
                 patch('core.automation._process_matches', return_value=True) as matches:
                before = observer.capture(action, params)
                self.assertFalse(observer.check(action, params, before)['ok'])
                windows.return_value = [11, 22]
                self.assertTrue(observer.check(action, params, before)['ok'])
                matches.return_value = False
                self.assertFalse(observer.check(action, params, before)['ok'])
                matches.return_value = True
                windows.return_value = [11, 22, 33]
                self.assertFalse(observer.check(action, params, before)['ok'])

    def test_unrelated_app_window_never_proves_requested_file_opened(self):
        for action in ('open_path', 'open_in_editor'):
            params = {'path': 'C:/fixture/relatorio.docx',
                      'postcondition': {'kind': 'window', 'app_name': 'notepad'}}
            observer = PostconditionObserver(SimpleNamespace())
            with self.subTest(action=action), self.assertRaises(ValueError):
                observer.capture(action, params)
            forged = {'spec': params['postcondition'], 'before': {11}}
            self.assertFalse(observer.check(action, params, forged)['ok'])

    def test_host_can_elevate_only_after_independent_transition(self):
        engine, edit, _ = self.uia()
        run = RunContext('altere o campo da fixture', lambda: False)
        run.effect_observer = EffectObserver(engine)
        params = {'postcondition': {'kind': 'uia', 'app_name': 'fixture', 'control': 'Campo',
                                   'property': 'value', 'expected': 'novo'}}
        def dispatch(_):
            edit.iface_value.CurrentValue = 'novo'
            return {'success': True, 'verified': False}
        result = run.execute_step('DESKTOP', 'type_text', params, dispatch,
                                  authorize_patch=lambda _: False, allow_directory=lambda _: False)
        self.assertEqual(result['evidence_level'], 3)
        self.assertTrue(result['verified'])


if __name__ == '__main__':
    unittest.main()
