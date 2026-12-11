"""Item 05: pedido de uma operação FILE com caminhos explícitos roda sem nenhuma inferência."""
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from core.file_contracts import direct_steps, request_roots, validate


class DirectStepsTests(unittest.TestCase):
    def test_network_destination_is_rejected_before_any_filesystem_probe(self):
        with patch('core.file_contracts.os.path.isdir') as probe:
            self.assertIsNone(direct_steps('Copie "C:/a.txt" para "\\\\servidor/share/a.txt"'))
            probe.assert_not_called()

    def test_local_junction_is_rejected_before_isdir_can_follow_it(self):
        from types import SimpleNamespace
        import stat
        with patch('pathlib.Path.lstat', return_value=SimpleNamespace(st_mode=stat.S_IFLNK)), \
                patch('core.file_contracts.os.path.isdir') as probe:
            self.assertIsNone(direct_steps('Copie "C:/a.txt" para "C:/redirecionado/b.txt"'))
            probe.assert_not_called()

    def test_single_explicit_operations_become_fixed_steps_inside_the_request_scope(self):
        with TemporaryDirectory() as root:
            (Path(root) / 'a.txt').write_text('x', encoding='utf-8')
            (Path(root) / 'b').mkdir()
            a, b = os.path.join(root, 'a.txt'), os.path.join(root, 'b')
            nova, c = os.path.join(root, 'nova'), os.path.join(root, 'c.txt')
            cases = {f'Crie a pasta "{nova}"': ('create_folder', {'path': nova}),
                     f'Copie "{a}" para a pasta "{b}"': ('copy_file', {'source': a, 'destination': os.path.join(b, 'a.txt')}),
                     f'copie o arquivo "{a}" para "{b}".': ('copy_file', {'source': a, 'destination': os.path.join(b, 'a.txt')}),
                     f'Mova "{a}" para "{c}"': ('move_file', {'source': a, 'destination': c})}
            for task, (action, params) in cases.items():
                with self.subTest(task=task):
                    steps = direct_steps(task)
                    self.assertEqual((steps[0]['action'], steps[0]['params']), (action, params))
                    self.assertEqual(validate(steps, request_roots(task)), '')

    def test_compound_relative_network_or_templated_requests_go_to_normal_planning(self):
        for task in (r'Crie a pasta "relativa"', r'Crie a pasta "C:\x" e copie tudo', r'Copie "\\srv\x" para "C:\y"',
                     r'Copie "\raiz\x" para "C:\y"', r'Crie a pasta "C:\{output_folder_1}"', r'Apague "C:\x"',
                     r'Copie todos os PDFs para "C:\y"'):
            with self.subTest(task=task):
                self.assertIsNone(direct_steps(task))


class NoInferenceTests(unittest.TestCase):
    def forbidden(self, *_args, **_kwargs):
        raise AssertionError('inferência num pedido FILE explícito')

    def test_maestro_and_file_agent_plan_without_calling_a_model(self):
        from agents.maestro import shortcut_open_plan
        from agents.file_agent import FileAgent
        from unittest.mock import Mock
        client = Mock(**{f'{name}.side_effect': self.forbidden for name in ('message', 'message_with_meta', 'converse')})
        with TemporaryDirectory() as root, patch('agents.base_agent.get_client', return_value=client):
            target = os.path.join(root, 'relatorios')
            task = f'Crie a pasta "{target}"'
            plan = shortcut_open_plan(task)
            self.assertEqual((plan['fast_path'], plan['subtasks'][0]['agent']), ('arquivo', 'FILE'))
            steps = FileAgent().plan({'task': task, 'original_task': task, 'params': {}})['steps']
            self.assertEqual((steps[0]['action'], steps[0]['params']), ('create_folder', {'path': target}))
            self.assertEqual((client.message.call_count, client.message_with_meta.call_count,
                              client.converse.call_count), (0, 0, 0))

    def test_headless_compiles_and_runs_an_explicit_copy_without_model_budget(self):
        from core.headless import compile_goal, execute
        from core.lab_budget import Budget
        from core.task_ledger import TaskLedger
        with TemporaryDirectory() as root:
            (Path(root) / 'a.txt').write_text('verde', encoding='utf-8')
            (Path(root) / 'b').mkdir()
            source, folder = os.path.join(root, 'a.txt'), os.path.join(root, 'b')
            goal = f'Copie "{source}" para a pasta "{folder}"'
            budget = Budget(0, 30, 0, 10000, lambda: False)
            request = compile_goal(goal, 'sessao', budget=budget)
            result = execute(request, TaskLedger(Path(root) / 'ledger'), 'direct-copy', budget=budget)
            self.assertEqual(result['status'], 'verified')
            self.assertEqual((Path(root) / 'b' / 'a.txt').read_text(encoding='utf-8'), 'verde')
            self.assertEqual(result['model_usage']['admitted_calls'], 0)


if __name__ == '__main__':
    unittest.main()
