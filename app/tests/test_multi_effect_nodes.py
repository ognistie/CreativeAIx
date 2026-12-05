"""Um nó lógico com vários efeitos: recibos por efeito e nenhum replay do prefixo."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from core.automation import AutomationEngine
from core.headless import execute, prepare
from core.read_checkpoint import _exclusive
from core.task_ledger import LedgerUnavailable, TaskLedger


class MultiEffectNodeTests(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.paths = [self.root / name for name in ('first', 'second', 'third')]
        self.request = {'goal': f'Na pasta "{self.root}", crie as pastas first, second e third', 'session': 'A',
                        'plan': {'subtasks': [{'agent': 'FILE', 'task': 'criar as pastas', 'steps': [
                            {'action': 'create_folder', 'params': {'path': str(path)}} for path in self.paths]}]}}
        self.ledger = TaskLedger(self.root / 'ledger')

    def test_split_preserves_logical_identity_and_dependencies(self):
        _, _, nodes = prepare(self.request)
        self.assertEqual([node['logical_node'] for node in nodes], [1, 1, 1])
        self.assertEqual([node['logical_step'] for node in nodes], [1, 2, 3])
        self.assertEqual([node.get('depends_on') for node in nodes], [None, 1, 2])

    def test_cancellation_between_effects_resumes_only_pending_suffix(self):
        engine = AutomationEngine(headless=True)
        dispatch = engine.execute
        stopped, calls = [False], []
        def effect(action, params):
            calls.append(params['path'])
            result = dispatch(action, params)
            if len(calls) == 1:
                stopped[0] = True
            return result
        engine.execute = effect
        with self.assertRaises(LedgerUnavailable):
            execute(self.request, self.ledger, 'sequence', executor=engine, cancelled=lambda: stopped[0])
        self.assertTrue(self.paths[0].exists())
        self.assertFalse(self.paths[1].exists())
        stopped[0] = False
        result = execute(self.request, self.ledger, 'sequence', executor=engine, resume=True)
        self.assertEqual(result['status'], 'verified')
        self.assertEqual(calls, [str(path) for path in self.paths])
        self.assertEqual(len([row for row in self.ledger.events('sequence') if row['type'] == 'graph_result']), 3)

    def test_crash_after_dispatch_blocks_unknown_effect_without_repeating_prefix(self):
        engine = AutomationEngine(headless=True)
        dispatch, calls = engine.execute, []
        def effect(action, params):
            calls.append(params['path'])
            result = dispatch(action, params)
            if len(calls) == 2:
                raise RuntimeError('queda após o segundo efeito')
            return result
        engine.execute = effect
        with self.assertRaises(RuntimeError):
            execute(self.request, self.ledger, 'sequence', executor=engine)
        with self.assertRaises(LedgerUnavailable):
            execute(self.request, self.ledger, 'sequence', executor=engine, resume=True)
        self.assertEqual(len(calls), 2)
        self.assertFalse(self.paths[2].exists())

    def test_concurrent_attempt_is_refused_before_any_effect(self):
        with _exclusive(self.ledger, 'sequence'):
            with self.assertRaises(LedgerUnavailable):
                execute(self.request, self.ledger, 'sequence')
        self.assertFalse(any(path.exists() for path in self.paths))

    def test_all_steps_are_validated_before_first_effect(self):
        self.request['plan']['subtasks'][0]['steps'][-1] = {'action': 'run_command', 'params': {'command': 'x'}}
        with self.assertRaises(ValueError):
            execute(self.request, self.ledger, 'sequence')
        self.assertFalse(any(path.exists() for path in self.paths))
