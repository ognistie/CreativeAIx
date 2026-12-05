"""Troca de foco e substituição de elementos comuns não autorizam despachos."""
from contextlib import ExitStack
from pathlib import Path
import sys
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from core import app_pilot, browser_pilot
from core.action_risk import NeedsConfirmation
from core.step_runtime import UncertainEffect


class PilotTargetRaces(TestCase):
    def run_action(self, module, action, mutation):
        state = {'front': True, 'element': ((1,), 'Pesquisar', 50000, '')}
        window = SimpleNamespace(handle=123, window_text=lambda: 'Página')
        snapshot = SimpleNamespace(win=window, title='Página', elements=[
            SimpleNamespace(id=1, name='Pesquisar', role='botao', elem=object())])
        pilot_class = module.AppPilot if module is app_pilot else module.BrowserPilot
        pilot = pilot_class.__new__(pilot_class)
        def check(*args, **kwargs):
            mutation(state)
            return False
        pilot._check = Mock(side_effect=check)
        wrapper = Mock()
        with ExitStack() as stack:
            stack.enter_context(patch('core.automation._is_front', side_effect=lambda _: state['front']))
            stack.enter_context(patch('core.automation._stable_window_label', side_effect=lambda value: value))
            stack.enter_context(patch.object(module.B, '_signature', return_value=('Página',)))
            stack.enter_context(patch.object(module.B, 'element_state', side_effect=lambda _: state['element']))
            stack.enter_context(patch.object(module.B, 'focused_state', side_effect=lambda: state['element']))
            stack.enter_context(patch.object(module.B, 'focused_edit_name', return_value='Pesquisar'))
            stack.enter_context(patch.object(module.B, 'wrap', return_value=wrapper))
            stack.enter_context(patch.object(module.B, 'wait_change', return_value=True))
            stack.enter_context(patch('core.app_pilot._changed', return_value=True))
            stack.enter_context(patch('pyautogui.press'))
            args = (action, {'id': 1, 'text': 'consulta', 'key': 'enter'}, snapshot)
            if module is app_pilot:
                args += (window, ('Página',))
            if mutation is stable:
                pilot._act(*args)
                wrapper.invoke.assert_called_once()
            else:
                with self.assertRaises(NeedsConfirmation):
                    pilot._act(*args)
                wrapper.assert_not_called()
                self.assertEqual(wrapper.mock_calls, [])

    def test_ordinary_click_stays_usable(self):
        for module in (browser_pilot, app_pilot):
            with self.subTest(module=module.__name__):
                self.run_action(module, 'click', stable)

    def test_focus_loss_blocks_non_sensitive_click_type_and_enter(self):
        for module in (browser_pilot, app_pilot):
            for action in ('click', 'type', 'press'):
                with self.subTest(module=module.__name__, action=action):
                    self.run_action(module, action, lambda state: state.update(front=False))

    def test_element_replacement_blocks_non_sensitive_click_and_type(self):
        for module in (browser_pilot, app_pilot):
            for action in ('click', 'type'):
                with self.subTest(module=module.__name__, action=action):
                    self.run_action(module, action, lambda state: state.update(
                        element=((2,), 'Pesquisar', 50000, '')))

    def test_ambiguous_invoke_never_retries_via_mouse(self):
        for module in (browser_pilot, app_pilot):
            pilot_class = module.AppPilot if module is app_pilot else module.BrowserPilot
            pilot = pilot_class.__new__(pilot_class)
            pilot._check = Mock(return_value=False)
            window = SimpleNamespace(handle=1, window_text=lambda: 'Página')
            snap = SimpleNamespace(win=window, title='Página', elements=[
                SimpleNamespace(id=1, role='botao', name='Pesquisar', elem=object())])
            wrapper = Mock()
            wrapper.invoke.side_effect = RuntimeError('resultado perdido')
            with self.subTest(module=module.__name__), \
                    patch('core.automation._is_front', return_value=True), \
                    patch.object(module.B, '_signature', return_value=('Página',)), \
                    patch.object(module.B, 'element_state', return_value=((1,), 'Pesquisar')), \
                    patch.object(module.B, 'supports_invoke', return_value=True), \
                    patch.object(module.B, 'wrap', return_value=wrapper):
                args = ('click', {'id': 1}, snap)
                if module is app_pilot:
                    args += (window, ('Página',))
                with self.assertRaises(UncertainEffect):
                    pilot._act(*args)
                wrapper.invoke.assert_called_once()
                wrapper.click_input.assert_not_called()


def stable(state):
    pass
