"""Reconciliação supervisionada de estado nativo com prova do nó completo; sem replay."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from core.conventional_resume import analyze, reconcile_observations, record_graph
from core.learned_plans import planner_version
from core.task_ledger import LedgerUnavailable, TaskLedger


class ObservedReconciliationTests(unittest.TestCase):
    def fixture(self, root, actions=('close_app',)):
        ledger = TaskLedger(Path(root))
        ledger.begin('native-fixture', 'Feche o aplicativo e leia o documento', session_id='A')
        record_graph(ledger, 'native-fixture', [{'agent': 'DESKTOP', 'task': 'feche o aplicativo'},
                     {'agent': 'FILE', 'task': 'leia o documento', 'depends_on': 1}])
        ledger.note('native-fixture', 'node_action_contract', node=1, actions=list(actions))
        ledger.step_started('native-fixture', 1, 'DESKTOP', 'close_app', {}, node=1)
        ledger.note('native-fixture', 'effect_observation_target', node=1, step=1, session='A',
                    policy=planner_version(), target={'version': 1, 'action': 'close_app',
                        'window': 77, 'pid': 42, 'process_started': 1.0})
        ledger._write('native-fixture', {'type': 'interrupted'}, required=True)
        return ledger

    def test_confirmed_local_state_unblocks_pending_read_without_effect_replay(self):
        with TemporaryDirectory() as root:
            ledger = self.fixture(root)
            self.assertFalse(analyze(ledger, 'native-fixture', session='A').resumable)
            with patch('core.effect_observation.EffectObserver.reconcile_target', return_value=True):
                report = reconcile_observations(ledger, 'native-fixture', session='A', operator='operador fixture')
            self.assertEqual(report['effects_replayed'], 0)
            self.assertFalse(report['goal_verified'])
            resumed = analyze(ledger, 'native-fixture', session='A')
            self.assertTrue(resumed.resumable)
            self.assertEqual(resumed.done, frozenset({1}))
            self.assertEqual(resumed.pending, frozenset({2}))

    def test_unknown_state_and_multi_action_node_do_not_become_complete(self):
        for actions, observed in ((('close_app',), False), (('close_app', 'open_path'), True)):
            with TemporaryDirectory() as root:
                ledger = self.fixture(root, actions)
                with patch('core.effect_observation.EffectObserver.reconcile_target', return_value=observed):
                    result = reconcile_observations(ledger, 'native-fixture', session='A', operator='operador')
                self.assertEqual(result['reconciled_nodes'], [])
                self.assertFalse(analyze(ledger, 'native-fixture', session='A').resumable)

    def test_session_policy_and_operator_cannot_be_bypassed(self):
        with TemporaryDirectory() as root:
            ledger = self.fixture(root)
            with self.assertRaises(PermissionError):
                reconcile_observations(ledger, 'native-fixture', session='A', operator='')
            with self.assertRaises(LedgerUnavailable):
                reconcile_observations(ledger, 'native-fixture', session='B', operator='operador')
            with patch('core.effect_observation.EffectObserver.reconcile_target', return_value=True), \
                 patch('core.learned_plans.planner_version', return_value='changed'):
                result = reconcile_observations(ledger, 'native-fixture', session='A', operator='operador')
            self.assertEqual(result['reconciled_nodes'], [])
