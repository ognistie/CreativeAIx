"""Replanejamento persistente: falha pré-efeito, retomada e prova de não repetição."""
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from core.composed_runtime import Stage, UnavailableBeforeEffect, execute_graph, open_graph
from core.graph_patch import PatchRejected, graph_digest
from core.run_context import RunContext
from core.task_ledger import LedgerUnavailable, TaskLedger


class DurableGraphPatchTests(unittest.TestCase):
    def test_renaming_task_without_changing_declared_strategy_is_no_progress(self):
        from core.composed_runtime import _durable_patch_plan
        from core.graph_patch import GraphPatch
        nodes = [{'agent': 'FILE', 'task': 'ler o arquivo', 'steps': [
            {'action': 'read_file', 'params': {'path': 'C:/fixture/ausente.txt'}}]}]
        run = RunContext('Na pasta C:/fixture, leia o arquivo', lambda: False)
        run.allowed_agents = ('FILE',)
        patch = GraphPatch.parse({'base': graph_digest(nodes), 'reason': 'tentar outra descrição', 'replace': [
            {'node': 1, 'with': {'agent': 'FILE', 'task': 'ler o arquivo novamente',
                                'params': {'steps': nodes[0]['steps']}}}]})
        with self.assertRaisesRegex(PatchRejected, 'progresso'):
            _durable_patch_plan(run, nodes, patch, 1, set())

    def execute(self, ledger, *, resume=False, crash=False, bad=False):
        nodes = [{'agent': 'FILE', 'task': 'ler origem'},
                 {'agent': 'DATA', 'task': 'planilha indisponível', 'depends_on': 1}]
        run = RunContext('Leia os dados e gere uma planilha', lambda: False, max_actions=20)
        run.allowed_agents = ('FILE', 'DATA')
        def factory(index):
            sub = deepcopy(nodes[index])
            def attempt(inputs):
                if index == 0:
                    self.calls.append('read')
                    return {'read': 'independent fixture'}
                if sub['task'] == 'planilha indisponível':
                    self.calls.append('pre-effect')
                    raise UnavailableBeforeEffect('adapter_unavailable')
                self.calls.append('alternative')
                if crash:
                    raise RuntimeError('queda depois de persistir o patch e antes do resultado')
                return {'verified': inputs[1]['read']}
            return Stage((attempt,), read_only=True, receipt=lambda v: v, reconcile=lambda v, inputs: v)
        stages = [factory(i) for i in range(len(nodes))]
        def propose(state):
            return {'base': state['base'], 'reason': 'adaptador alternativo disponível',
                    'replace': [{'node': 1 if bad else 2, 'with': {
                        'agent': 'DATA', 'task': 'planilha alternativa', 'requires': [1] if not bad else []}}]}
        with open_graph(run, ledger, 'durable-patch', nodes, stages, scope='fixture', resume=resume,
                        stage_for=factory) as checkpoint:
            return execute_graph(run, nodes, stages, checkpoint=checkpoint, patcher=propose, stage_for=factory)

    def setUp(self):
        self.calls = []

    def test_alternative_solves_failure_without_repeating_completed_node(self):
        with TemporaryDirectory() as root:
            ledger = TaskLedger(Path(root))
            values = self.execute(ledger)
            self.assertEqual(values[2], {'verified': 'independent fixture'})
            self.assertEqual(self.calls, ['read', 'pre-effect', 'alternative'])
            self.calls.clear()
            restored = self.execute(TaskLedger(Path(root)), resume=True)
            self.assertEqual(restored, values)
            self.assertEqual(self.calls, [])

    def test_restart_after_patch_does_not_return_to_failed_strategy(self):
        with TemporaryDirectory() as root:
            ledger = TaskLedger(Path(root))
            with self.assertRaises(RuntimeError):
                self.execute(ledger, crash=True)
            self.calls.clear()
            self.execute(TaskLedger(Path(root)), resume=True)
            self.assertEqual(self.calls, ['alternative'])

    def test_completed_node_cannot_be_replaced(self):
        with TemporaryDirectory() as root:
            with self.assertRaises(PatchRejected):
                self.execute(TaskLedger(Path(root)), bad=True)
            self.assertEqual(self.calls, ['read', 'pre-effect'])

    def test_tampered_patch_is_not_replayed(self):
        with TemporaryDirectory() as root:
            ledger = TaskLedger(Path(root))
            self.execute(ledger)
            path = ledger._path('durable-patch')
            text = path.read_text(encoding='utf-8')
            path.write_text(text.replace('planilha alternativa', 'estratégia trocada'), encoding='utf-8')
            self.calls.clear()
            with self.assertRaises(LedgerUnavailable):
                self.execute(TaskLedger(Path(root)), resume=True)
            self.assertEqual(self.calls, [])
