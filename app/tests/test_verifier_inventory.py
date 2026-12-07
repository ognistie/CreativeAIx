"""Inventário vivo: ação com efeito nova não entra sem verificador independente ou justificativa."""
import re
from pathlib import Path
import unittest

from core.conventional_resume import READ_ONLY
from core.headless import HEADLESS_ACTIONS
from core.verification import classify

APP = Path(__file__).resolve().parents[1]
# Sem verificador independente; o resultado fica no máximo "observed"/"operational", nunca E3/E4.
UNVERIFIED = {
    # interface e navegador: só observação visual/UIA, exige ambiente real para prova independente
    'app_search', 'app_task', 'app_type', 'browser_click', 'browser_task', 'click', 'close_app', 'hotkey',
    'type_text', 'uia_click', 'uia_type', 'vision_click', 'vision_type', 'web_click', 'web_goto', 'web_key',
    'web_new_tab', 'web_screenshot', 'web_type', 'excel_write', 'blank_document',
    # abertura/navegação: efeito operacional sem estado durável a conferir
    'open_app', 'open_in_editor', 'open_path', 'open_url',
    # processos: confirmação explícita obrigatória antes do efeito
    'ext_code_task', 'pip_install', 'run_command', 'run_python',
}


def actions_and_verified():
    source = (APP / 'core' / 'automation.py').read_text(encoding='utf-8')
    start = source.index('MAP = {')
    actions = set(re.findall(r"['\"]([a-z_]+)['\"]\s*:", source[start:source.index('\n        }', start)]))
    verifier = (APP / 'core' / 'verification.py').read_text(encoding='utf-8')
    verified = set(re.findall(r"action == ['\"]([a-z_]+)", verifier))
    for group in re.findall(r"action in \(([^)]*)\)", verifier):
        verified |= set(re.findall(r"['\"]([a-z_]+)['\"]", group))
    return actions, verified


class VerifierInventoryTests(unittest.TestCase):
    def test_every_effectful_action_has_a_verifier_or_an_explicit_justified_gap(self):
        actions, verified = actions_and_verified()
        effectful = actions - READ_ONLY
        self.assertEqual(effectful - verified, UNVERIFIED)
        self.assertEqual(UNVERIFIED & verified, set())

    def test_headless_only_admits_actions_with_independent_verifiers(self):
        _actions, verified = actions_and_verified()
        self.assertEqual(HEADLESS_ACTIONS - verified, set())

    def test_success_without_independent_check_is_never_reported_as_verified(self):
        self.assertEqual(classify({'success': True}), 'operational')
        self.assertEqual(classify({'success': True, 'executor_confirmed': True}), 'observed')
        self.assertEqual(classify({'success': True, 'verified': True}), 'verified')


if __name__ == '__main__':
    unittest.main()
