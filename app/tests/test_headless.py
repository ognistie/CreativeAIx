"""Contratos da CLI: validação prévia, execução real e ausência de replay."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from core.headless import execute, prepare
from core.task_ledger import LedgerUnavailable, TaskLedger


class HeadlessTests(unittest.TestCase):
    def request(self, path):
        goal = f'Crie a pasta "{path}"'
        return {'goal': goal, 'session': 'test-session', 'plan': {'subtasks': [
            {'agent': 'FILE', 'task': goal, 'steps': [{'action': 'create_folder', 'params': {'path': str(path)}}]}
        ]}}

    def test_execute_real_and_resume_does_not_write_again(self):
        with TemporaryDirectory() as root:
            path = Path(root) / 'fixture.txt'
            request = self.request(path)
            ledger = TaskLedger(Path(root) / 'ledger')
            result = execute(request, ledger, 'headless-fixture')
            self.assertEqual(result['status'], 'verified')
            self.assertTrue(path.is_dir())
            before = path.stat().st_mtime_ns
            result = execute(request, TaskLedger(ledger.root), 'headless-fixture', resume=True)
            self.assertEqual(before, path.stat().st_mtime_ns)
            self.assertEqual(result['actions'], 0)
            path.rmdir()
            with self.assertRaises(LedgerUnavailable):
                execute(request, ledger, 'headless-fixture', resume=True)

    def test_unknown_effect_after_crash_is_not_repeated(self):
        class Crash:
            calls = 0
            def execute(self, action, params):
                self.calls += 1
                Path(params['path']).mkdir()
                raise RuntimeError('queda sintética após o efeito')
        with TemporaryDirectory() as root:
            path = Path(root) / 'fixture.txt'
            ledger = TaskLedger(Path(root) / 'ledger')
            executor = Crash()
            with self.assertRaises(RuntimeError):
                execute(self.request(path), ledger, 'crash-fixture', executor=executor)
            with self.assertRaises(LedgerUnavailable):
                execute(self.request(path), ledger, 'crash-fixture', resume=True, executor=executor)
            self.assertEqual(executor.calls, 1)

    def test_entire_plan_is_checked_before_effects(self):
        with TemporaryDirectory() as root:
            request = self.request(Path(root) / 'fixture.txt')
            request['plan']['subtasks'].append({'agent': 'DESKTOP', 'task': 'clique',
                'steps': [{'action': 'click', 'params': {'x': 1, 'y': 1}}]})
            with self.assertRaises(ValueError):
                prepare(request)
            request = self.request(Path(root) / 'fixture.txt')
            request['plan']['subtasks'][0]['steps'][0]['params']['_effect_checked'] = True
            with self.assertRaises(ValueError):
                prepare(request)

    def test_session_and_cancellation_are_bound(self):
        with TemporaryDirectory() as root:
            path = Path(root) / 'fixture.txt'
            ledger = TaskLedger(Path(root) / 'ledger')
            request = self.request(path)
            execute(request, ledger, 'bound')
            request['session'] = 'other-session'
            with self.assertRaises(LedgerUnavailable):
                execute(request, ledger, 'bound', resume=True)
            with self.assertRaises(LedgerUnavailable):
                execute(self.request(Path(root) / 'absent.txt'), ledger, 'cancelled', cancelled=lambda: True)
            self.assertFalse((Path(root) / 'absent.txt').exists())

    def test_budget_survives_restart_without_expanding_permission(self):
        with TemporaryDirectory() as root:
            first, second = Path(root) / 'first', Path(root) / 'second'
            request = self.request(first)
            request['goal'] = f'Na pasta "{root}", crie as pastas first e second'
            request['plan']['subtasks'].append({
                'agent': 'FILE', 'task': f'Crie a pasta "{second}"', 'depends_on': 1,
                'steps': [{'action': 'create_folder', 'params': {'path': str(second)}}]})
            ledger = TaskLedger(Path(root) / 'ledger')
            with self.assertRaises(LedgerUnavailable):
                execute(request, ledger, 'limited', max_actions=1)
            self.assertTrue(first.is_dir())
            self.assertFalse(second.exists())
            with self.assertRaises(LedgerUnavailable):
                execute(request, ledger, 'limited', max_actions=1, resume=True)
            self.assertFalse(second.exists())

    def test_changed_read_input_is_not_silently_rebound_on_resume(self):
        with TemporaryDirectory() as root:
            path = Path(root) / 'fixture.txt'
            path.write_text('entrada original', encoding='utf-8')
            goal = f'Leia o arquivo "{path}"'
            request = {'goal': goal, 'session': 'A', 'plan': {'subtasks': [
                {'agent': 'FILE', 'task': goal, 'steps': [{'action': 'read_file', 'params': {'path': str(path)}}]}]}}
            ledger = TaskLedger(Path(root) / 'ledger')
            execute(request, ledger, 'read-bound')
            path.write_text('entrada substituída', encoding='utf-8')
            with self.assertRaises(LedgerUnavailable):
                execute(request, ledger, 'read-bound', resume=True)


class StructuredOutputTests(unittest.TestCase):
    """Saída de nó anterior só entra como caminho verificado e passa de novo pela política."""

    def request(self, root, destination, *, depends_on=1):
        root = Path(root)
        (root / 'origem.txt').write_text('verde', encoding='utf-8')
        goal = f'Na pasta "{root}" crie a subpasta saida e copie origem.txt para ela'
        copy = {'agent': 'FILE', 'task': 'Copie origem.txt para a pasta criada',
                'steps': [{'action': 'copy_file', 'params': {'source': str(root / 'origem.txt'), 'destination': destination}}]}
        if depends_on is not None:
            copy['depends_on'] = depends_on
        return {'goal': goal, 'session': 'test-session', 'plan': {'subtasks': [
            {'agent': 'FILE', 'task': 'Crie a subpasta saida',
             'steps': [{'action': 'create_folder', 'params': {'path': str(root / 'saida')}}]}, copy]}}

    def test_folder_of_previous_node_is_materialized_and_resume_does_not_repeat(self):
        with TemporaryDirectory() as root:
            request = self.request(root, '{output_folder_1}/origem.txt')
            ledger = TaskLedger(Path(root) / 'ledger')
            result = execute(request, ledger, 'structured-output')
            self.assertEqual(result['status'], 'verified')
            copied = Path(root) / 'saida' / 'origem.txt'
            self.assertEqual(copied.read_text(encoding='utf-8'), 'verde')
            before = copied.stat().st_mtime_ns
            again = execute(request, TaskLedger(ledger.root), 'structured-output', resume=True)
            self.assertEqual(again['actions'], 0)
            self.assertEqual(before, copied.stat().st_mtime_ns)
            copied.unlink()
            with self.assertRaises(LedgerUnavailable):
                execute(request, TaskLedger(ledger.root), 'structured-output', resume=True)

    def test_text_or_undeclared_markers_are_refused_before_any_effect(self):
        with TemporaryDirectory() as root:
            for destination, depends_on in (('{output_text_1}', 1), ('{output_summary_1}/x.txt', 1),
                                            ('{output_folder_1}/origem.txt', None)):
                with self.subTest(destination=destination, depends_on=depends_on):
                    with self.assertRaises(ValueError):
                        prepare(self.request(root, destination, depends_on=depends_on))
            self.assertFalse((Path(root) / 'saida').exists())

    def test_concrete_value_outside_the_request_scope_is_denied_before_the_copy(self):
        with TemporaryDirectory() as root:
            request = self.request(root, '{output_folder_1}/../../fora-do-escopo.txt')
            with self.assertRaises(LedgerUnavailable):
                execute(request, TaskLedger(Path(root) / 'ledger'), 'structured-escape')
            self.assertFalse((Path(root).parent / 'fora-do-escopo.txt').exists())

    def test_multi_step_node_receives_the_cited_node_as_an_explicit_dependency(self):
        from core.headless_plan import expand_effects
        nodes = [{'agent': 'FILE', 'task': 'a', 'steps': [{'action': 'create_folder', 'params': {'path': 'C:/a'}}]},
                 {'agent': 'FILE', 'task': 'b', 'depends_on': 1, 'steps': [
                     {'action': 'create_folder', 'params': {'path': 'C:/b'}},
                     {'action': 'copy_file', 'params': {'source': 'C:/x', 'destination': '{output_folder_1}/x'}}]}]
        expanded = expand_effects(nodes)
        self.assertEqual(expanded[2]['depends_on'], 2)
        self.assertEqual(expanded[2]['requires'], [1])

    def test_declarative_flow_runs_with_zero_inference(self):
        from unittest.mock import patch
        from core.ai_client import AIClient, observe_calls

        def forbidden(*_args, **_kwargs):
            raise AssertionError('inferência durante fluxo declarativo')
        with TemporaryDirectory() as root, observe_calls() as calls, \
                patch.object(AIClient, 'message_with_meta', forbidden), patch.object(AIClient, 'converse', forbidden), \
                patch.object(AIClient, 'count_input_tokens', forbidden):
            result = execute(self.request(root, '{output_folder_1}/origem.txt'),
                             TaskLedger(Path(root) / 'ledger'), 'zero-inference')
        self.assertEqual(result['status'], 'verified')
        self.assertEqual(result['paid_calls'], 0)
        self.assertEqual(result['model_usage']['admitted_calls'], 0)
        self.assertEqual(calls, [])
