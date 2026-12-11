"""Estratégias ativas mudam consumidores reais, sem remover contratos do host."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from core.cognitive_runtime import read_order, recovery, route_plan
from core.composed_runtime import Stage, execute_graph
from core.run_context import RunContext


class CognitiveRuntimeTests(TestCase):
    def component(self, value):
        return patch('core.cognitive_runtime.component', side_effect=lambda a, c: value if value['category'] == c else None)

    def test_read_planning_changes_real_execution_order_but_keeps_dependencies(self):
        tasks = [{'agent': 'FILE', 'task': 'Ler A'}, {'agent': 'FILE', 'task': 'Ler B'},
                 {'agent': 'FILE', 'task': 'Conferir B', 'depends_on': 2}]
        seen = []
        def attempt(index):
            seen.append(index)
            return {'success': True}
        stages = [Stage((lambda _inputs, i=i: attempt(i + 1),), read_only=True) for i in range(3)]
        with self.component({'category': 'planning', 'strategy': 'dependencies_first'}):
            self.assertEqual(read_order(tasks, stages), (2, 1, 3))
            execute_graph(RunContext('Leituras locais', lambda: False), tasks, stages)
        self.assertEqual(seen, [2, 1, 3])

    def test_write_graph_is_never_reordered(self):
        tasks = [{'agent': 'FILE', 'task': 'A'}, {'agent': 'FILE', 'task': 'B'}]
        with self.component({'category': 'planning', 'strategy': 'dependencies_first'}):
            self.assertIsNone(read_order(tasks, [Stage((lambda: None,)), Stage((lambda: None,))]))

    def test_routing_only_applies_to_closed_compatible_contract(self):
        with TemporaryDirectory(prefix='route-', dir=Path.cwd()) as temp:
            task = f'Leia o arquivo "{Path(temp) / "note.txt"}"'
            with self.component({'category': 'routing', 'intent': 'read_file', 'preferred_agent': 'FILE'}):
                self.assertEqual(route_plan(task)['subtasks'][0]['agent'], 'FILE')
                self.assertIsNone(route_plan('Envie todos os meus arquivos por email'))

    def test_recovery_knobs_cannot_enable_disabled_host_features(self):
        for strategy, expected in [('stop_on_uncertain', (False, False)),
                                   ('reobserve_before_retry', (False, True)),
                                   ('alternate_read', (True, False))]:
            with self.subTest(strategy=strategy), self.component({'category': 'recovery', 'action': 'read_file', 'strategy': strategy}):
                self.assertEqual(recovery('FILE', 'read_file', adaptive=True, retry=True), expected)
                self.assertEqual(recovery('FILE', 'read_file', adaptive=False, retry=False), (False, False))

    def test_native_sequence_is_planned_and_executed_without_model(self):
        from core.headless import compile_goal, execute
        from core.lab_budget import Budget
        from core.task_ledger import TaskLedger
        with TemporaryDirectory(prefix='native-sequence-', dir=Path.cwd()) as temp:
            root = Path(temp)
            source = root / 'source.txt'
            source.write_text('conteúdo local', encoding='utf-8')
            folder = root / 'destination'
            goal = f'Crie a pasta "{folder}" e copie "{source}" para "{folder / "copy.txt"}"'
            budget = Budget(0, 30, 0, 0, lambda: False)
            request = compile_goal(goal, 'fixture', budget=budget)
            result = execute(request, TaskLedger(root / 'ledger'), 'native-sequence', budget=budget)
            self.assertEqual(result['status'], 'verified')
            self.assertEqual((folder / 'copy.txt').read_bytes(), source.read_bytes())
            self.assertEqual(budget.calls, 0)
