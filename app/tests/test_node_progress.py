"""Recuperação convencional de prefixos reais, incluindo queda antes de step_finished."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock

from core.conventional_resume import analyze, claim, command, record_graph
from core.node_progress import record_contract, record_receipt, restore_step
from core.task_ledger import LedgerUnavailable, TaskLedger


class NodeProgressTests(unittest.TestCase):
    def fixture(self, root):
        ledger = TaskLedger(root / 'ledger')
        token = '20261205_100000_abcd'
        goal = f'Na pasta "{root}", crie as pastas first e second'
        steps = [{'action': 'create_folder', 'params': {'path': str(root / name)}} for name in ('first', 'second')]
        plan = [{'agent': 'FILE', 'task': goal}]
        ledger.begin(token, goal, session_id='A')
        record_graph(ledger, token, plan)
        record_contract(ledger, token, 1, steps, 'A', 'FILE')
        ledger.checkpoint(token, 1, None, 'ready')
        ledger.step_started(token, 1, 'FILE', 'create_folder', steps[0]['params'], node=1)
        (root / 'first').mkdir()
        result = {'success': True, 'verified': True, 'evidence_level': 3, 'complete': True}
        record_receipt(ledger, token, 1, 1, 1, steps, result)
        ledger._write(token, {'type': 'interrupted'}, required=True)
        return ledger, token, steps

    def test_receipt_before_finished_event_preserves_prefix(self):
        with TemporaryDirectory() as temporary:
            root = Path(temporary)
            ledger, token, steps = self.fixture(root)
            plan = analyze(ledger, token, session='A')
            self.assertTrue(plan.resumable, plan.reason)
            self.assertEqual(set(plan.prefixes), {1})
            with claim(ledger, plan, '20261205_100001_abcd'):
                result = restore_step(plan.prefixes[1], steps, 1)
                self.assertTrue(result['verified'])
                self.assertFalse((root / 'second').exists())
            with self.assertRaises(LedgerUnavailable):
                with claim(ledger, plan, '20261205_100002_abcd'):
                    pass

    def test_changed_resource_or_plan_never_replays_prefix(self):
        with TemporaryDirectory() as temporary:
            root = Path(temporary)
            ledger, token, steps = self.fixture(root)
            plan = analyze(ledger, token, session='A')
            changed = [*steps, {'action': 'create_folder', 'params': {'path': str(root / 'third')}}]
            with self.assertRaises(LedgerUnavailable):
                restore_step(plan.prefixes[1], changed, 1)
            (root / 'first').rmdir()
            self.assertFalse(analyze(ledger, token, session='A').resumable)

    def test_unknown_second_effect_still_blocks(self):
        with TemporaryDirectory() as temporary:
            root = Path(temporary)
            ledger, token, steps = self.fixture(root)
            ledger.step_started(token, 2, 'FILE', 'create_folder', steps[1]['params'], node=1)
            self.assertFalse(analyze(ledger, token, session='A').resumable)

    def test_controller_real_resumes_only_suffix(self):
        from tests.test_task_ledger import ControllerIntegration
        with TemporaryDirectory() as temporary:
            root = Path(temporary)
            ledger, token, steps = self.fixture(root)
            agent = Mock(spec=['plan'])
            agent.plan.return_value = {'steps': steps}
            dispatched = []
            def execute(action, params):
                dispatched.append(params['path'])
                Path(params['path']).mkdir()
                return {'success': True, 'verified': True}
            harness = ControllerIntegration('test_conventional_requests_run_three_graphs_through_shared_coordinator')
            harness.run_task([], ledger, goal=command(token), agents={'FILE': agent},
                             execute_step=execute, session_id='A')
            self.assertEqual(dispatched, [str(root / 'second')])


if __name__ == '__main__':
    unittest.main()
