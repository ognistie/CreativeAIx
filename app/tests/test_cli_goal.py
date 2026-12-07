"""Pedidos convencionais: planejamento existente, admissão e inferência apenas autorizada."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock
import unittest
from core.headless import compile_goal, execute
from core.lab_budget import Budget, RequestLimit
from core.task_ledger import TaskLedger


class GoalCliTests(unittest.TestCase):
    def test_resume_rejects_replacement_requests_and_goals(self):
        from contextlib import redirect_stderr
        from io import StringIO
        from scripts.harness_cli import main
        with TemporaryDirectory() as root, redirect_stderr(StringIO()):
            ledger = Path(root) / 'ledger'
            for replacement in (['replacement.json'], ['--goal', 'outro pedido']):
                self.assertEqual(main(['--ledger', str(ledger), '--resume', 'existing', *replacement]), 1)
            self.assertFalse(ledger.exists())

    def test_actual_headless_executor_applies_durable_patch_after_pre_effect_failure(self):
        from core.automation import AutomationEngine
        from unittest.mock import patch
        with TemporaryDirectory() as root:
            folder = Path(root)
            source = folder / 'entrada.txt'; source.write_text('evidência real da fixture', encoding='utf-8')
            goal = f'Na pasta "{folder}", leia o arquivo entrada.txt'
            request = {'goal': goal, 'session': 'A', 'plan': {'subtasks': [
                {'agent': 'FILE', 'task': 'ler a origem', 'steps': [{'action': 'read_file', 'params': {'path': str(folder / 'ausente.txt')}}]}]}}
            engine = AutomationEngine(headless=True)
            original = engine.execute
            count = [0]
            def dispatch(action, params):
                count[0] += 1
                return original(action, params)
            engine.execute = dispatch
            def propose(state):
                return {'base': state['base'], 'reason': 'mesma leitura com adaptador recuperado', 'replace': [
                    {'node': 1, 'with': {'agent': 'FILE', 'task': 'ler a origem recuperada', 'params': {
                        'steps': [{'action': 'read_file', 'params': {'path': str(source)}}]}}}]}
            ledger = TaskLedger(folder / 'ledger')
            result = execute(request, ledger, 'adaptive-cli', executor=engine, patcher=propose)
            self.assertEqual(result['status'], 'verified')
            self.assertEqual(count[0], 2)
            self.assertTrue(any(e['type'] == 'graph_patch' for e in ledger.events('adaptive-cli')))
    def test_replanning_after_a_completed_effect_never_repeats_or_rewrites_it(self):
        """Item 04: nó 1 cria a pasta; nó 2 falha antes do efeito; só o nó 2 pode mudar e o nó 1 roda uma vez."""
        from core.automation import AutomationEngine
        from core.graph_patch import PatchRejected
        for wrong in (True, False):
            with self.subTest(wrong=wrong), TemporaryDirectory() as root:
                folder = Path(root)
                source = folder / 'entrada.txt'; source.write_text('dado real', encoding='utf-8')
                created = folder / 'saida'
                goal = f'Na pasta "{folder}", crie a pasta saida e leia o arquivo entrada.txt'
                request = {'goal': goal, 'session': 'A', 'plan': {'subtasks': [
                    {'agent': 'FILE', 'task': 'criar a pasta', 'steps': [{'action': 'create_folder', 'params': {'path': str(created)}}]},
                    {'agent': 'FILE', 'task': 'ler a origem', 'depends_on': 1,
                     'steps': [{'action': 'read_file', 'params': {'path': str(folder / 'ausente.txt')}}]}]}}
                engine = AutomationEngine(headless=True)
                original, calls = engine.execute, []
                def dispatch(action, params):
                    calls.append(action)
                    return original(action, params)
                engine.execute = dispatch
                def propose(state):
                    node, path = (1, created) if wrong else (2, source)
                    action = 'create_folder' if wrong else 'read_file'
                    return {'base': state['base'], 'reason': 'replanejar', 'replace': [
                        {'node': node, 'with': {'agent': 'FILE', 'task': 'alternativa', 'params': {
                            'steps': [{'action': action, 'params': {'path': str(path)}}]}}}]}
                ledger = TaskLedger(folder / 'ledger')
                if wrong:
                    with self.assertRaises(PatchRejected):
                        execute(request, ledger, 'replan', executor=engine, patcher=propose)
                else:
                    self.assertEqual(execute(request, ledger, 'replan', executor=engine, patcher=propose)['status'], 'verified')
                    self.assertIn('graph_patch', [e['type'] for e in ledger.events('replan')])
                self.assertEqual(calls.count('create_folder'), 1)
                self.assertTrue(created.is_dir())

    def test_explicit_read_executes_without_model(self):
        with TemporaryDirectory() as root:
            path = Path(root) / 'fixture.txt'; path.write_text('evidência sintética', encoding='utf-8')
            budget = Budget(0, 30, 0, 10000, lambda: False)
            request = compile_goal(f'Leia o arquivo "{path}"', 'A', budget=budget)
            result = execute(request, TaskLedger(Path(root) / 'ledger'), 'goal', budget=budget)
            self.assertEqual(result['status'], 'verified')
            self.assertEqual(result['model_usage']['admitted_calls'], 0)

    def test_models_are_not_called_without_explicit_permission(self):
        maestro = Mock()
        with self.assertRaises(RequestLimit):
            compile_goal('faça uma análise', 'A', budget=Budget(5, 30, 3, 10000, lambda: False), maestro=maestro)
        maestro.analyze.assert_not_called()

    def test_existing_agents_compile_plan_and_gui_scope_is_refused(self):
        with TemporaryDirectory() as root:
            # Pedido de uma operação com caminho absoluto citado não passa por modelo algum (item 05).
            direct = compile_goal(f'Crie a pasta "{root}"', 'A', budget=Budget(0, 30, 0, 10000, lambda: False))
            self.assertEqual(direct['plan']['subtasks'][0]['steps'][0]['action'], 'create_folder')
            goal = f'Organize os relatórios na pasta "{root}"'
            maestro = Mock()
            maestro.analyze.return_value = {'subtasks': [{'agent': 'FILE', 'task': goal}]}
            agent = Mock()
            agent.plan.return_value = {'steps': [{'action': 'create_folder', 'params': {'path': root}}]}
            request = compile_goal(goal, 'A', budget=Budget(1, 30, 2, 10000, lambda: False),
                                   allow_models=True, maestro=maestro, agents={'FILE': agent})
            self.assertEqual(request['plan']['subtasks'][0]['steps'][0]['action'], 'create_folder')
            agent.plan.assert_called_once()
            maestro.analyze.return_value = {'subtasks': [{'agent': 'DESKTOP', 'task': 'abra o editor'}]}
            with self.assertRaises(ValueError):
                compile_goal('abra o editor', 'A', budget=Budget(1, 30, 2, 10000, lambda: False),
                             allow_models=True, maestro=maestro, agents={'FILE': agent})
