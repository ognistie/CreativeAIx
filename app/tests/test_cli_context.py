"""Contexto persistente e terminal real, sem modelos ou perfil pessoal."""
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from core.cli_context import conversation_context, recent_results, resolve_goal
from core.headless import compile_goal, execute
from core.lab_budget import Budget
from core.task_ledger import LedgerUnavailable, TaskLedger


class CliContextTests(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.path = self.root / 'entrada.txt'
        self.path.write_text('conteúdo da fixture', encoding='utf-8')
        self.ledger = TaskLedger(self.root / 'ledger')

    def read(self, token='first', session='A', goal=None):
        request = compile_goal(goal or f'Leia o arquivo "{self.path}"', session,
                               budget=Budget(0, 30, 0, 10000, lambda: False))
        return execute(request, self.ledger, token)

    def test_context_survives_restart_and_has_provenance_without_file_text(self):
        result = self.read()
        self.assertEqual(result['outputs'][0]['text'], 'conteúdo da fixture')
        ledger = TaskLedger(self.ledger.root)
        resolved = resolve_goal('Leia o último arquivo', ledger, 'A')
        self.assertEqual(resolved, f'Leia o arquivo "{self.path.as_posix()}"')
        context = conversation_context(ledger, 'A')
        self.assertIn('sha256', context)
        self.assertIn('"trust": "data"', context)
        self.assertNotIn('conteúdo da fixture', self.ledger._path('first').read_text(encoding='utf-8'))

    def test_other_session_cannot_resolve_reference_or_receive_context(self):
        self.read()
        for goal in ('Leia o último arquivo', 'Leia o arquivo do resultado first:1'):
            with self.assertRaises(ValueError):
                resolve_goal(goal, self.ledger, 'B')
        self.assertNotIn(str(self.path), conversation_context(self.ledger, 'B'))
        self.assertEqual(recent_results(self.ledger, 'B'), [])

    def test_changed_source_blocks_reference_and_is_omitted_from_model_context(self):
        self.read()
        self.path.write_text('substituição', encoding='utf-8')
        with self.assertRaises(LedgerUnavailable):
            resolve_goal('Leia o arquivo anterior', self.ledger, 'A')
        self.assertNotIn('first', conversation_context(self.ledger, 'A'))

    def test_compound_read_is_ambiguous_until_node_is_explicit(self):
        other = self.root / 'segunda.txt'
        other.write_text('segunda fixture', encoding='utf-8')
        result = self.read(goal=f'Leia "{self.path}" e "{other}"')
        self.assertEqual([row['text'] for row in result['outputs']], ['conteúdo da fixture', 'segunda fixture'])
        with self.assertRaises(ValueError):
            resolve_goal('Leia o último arquivo', self.ledger, 'A')
        self.assertEqual(resolve_goal('Leia o arquivo do resultado first:2', self.ledger, 'A'),
                         f'Leia o arquivo "{other.as_posix()}"')

    def test_failed_graph_does_not_publish_partial_context(self):
        missing = self.root / 'ausente.txt'
        with self.assertRaises(RuntimeError):
            self.read(goal=f'Leia "{self.path}" e "{missing}"')
        self.assertEqual(recent_results(self.ledger, 'A'), [])

    def test_resume_preserves_reference_without_duplicate_turn(self):
        self.read()
        request = compile_goal(f'Leia o arquivo "{self.path}"', 'A',
                               budget=Budget(0, 30, 0, 10000, lambda: False))
        execute(request, self.ledger, 'first', resume=True)
        self.assertEqual(len(recent_results(self.ledger, 'A')), 1)
        self.assertEqual(resolve_goal('Leia o último arquivo', self.ledger, 'A'),
                         f'Leia o arquivo "{self.path.as_posix()}"')

    def test_compound_scope_does_not_authorize_other_files(self):
        from core.action_policy import authorize
        second = self.root / 'segunda.txt'
        second.write_text('segunda', encoding='utf-8')
        goal = f'Leia "{self.path}" e "{second}"'
        self.assertFalse(authorize('FILE', goal, 'read_file', {'path': str(second)}))
        self.assertTrue(authorize('FILE', goal, 'read_file', {'path': str(self.root / 'terceira.txt')}))

    def test_real_interactive_process_and_restart(self):
        script = Path(__file__).resolve().parents[1] / 'scripts' / 'harness_cli.py'
        data = self.root / 'data'
        data.mkdir()
        env = {**os.environ, 'PYTHONIOENCODING': 'utf-8', 'CREATIVE_AIX_DATA_DIR': str(data),
               'CREATIVE_AIX_RELEASE_ID': 'a' * 64,
               'CREATIVE_AIX_ACTION_LOG': str(data / 'actions.jsonl')}
        command = [sys.executable, str(script), '--ledger', str(self.ledger.root), '--session', 'A']
        process = subprocess.run([*command, '--interactive'], input=(
            f'Leia o arquivo "{self.path}"\nLeia o último arquivo\n/sair\n'),
            capture_output=True, text=True, encoding='utf-8', env=env, timeout=30)
        self.assertEqual(process.returncode, 0, process.stderr)
        rows = [json.loads(line) for line in process.stdout.splitlines()]
        results = [row for row in rows if row.get('status') == 'verified']
        self.assertEqual(len(results), 2, process.stderr)
        self.assertTrue(all(row['outputs'][0]['text'] == 'conteúdo da fixture' for row in results))
        resumed = subprocess.run([*command, '--resume', results[0]['task_id']],
                                 capture_output=True, text=True, encoding='utf-8', env=env, timeout=30)
        self.assertEqual(resumed.returncode, 0, resumed.stderr)
        self.assertEqual(json.loads(resumed.stdout.splitlines()[-1])['status'], 'verified')
        restarted = subprocess.run([*command, '--goal', 'Leia o arquivo anterior'],
                                   capture_output=True, text=True, encoding='utf-8', env=env, timeout=30)
        self.assertEqual(restarted.returncode, 0, restarted.stderr)
        self.assertEqual(json.loads(restarted.stdout.splitlines()[-1])['outputs'][0]['text'], 'conteúdo da fixture')

    def test_declarative_request_is_persisted_for_token_only_resume(self):
        from contextlib import redirect_stdout, redirect_stderr
        from io import StringIO
        from scripts.harness_cli import main
        target = self.root / 'created'
        goal = f'Crie a pasta "{target}"'
        request = {'goal': goal, 'session': 'A', 'plan': {'subtasks': [
            {'agent': 'FILE', 'task': goal, 'steps': [{'action': 'create_folder', 'params': {'path': str(target)}}]}]}}
        path = self.root / 'request.json'
        path.write_text(json.dumps(request), encoding='utf-8')
        output = StringIO()
        with redirect_stdout(output), redirect_stderr(StringIO()):
            self.assertEqual(main([str(path), '--ledger', str(self.ledger.root)]), 0)
        result = json.loads(output.getvalue().splitlines()[-1])
        stamp = target.stat().st_mtime_ns
        with redirect_stdout(StringIO()), redirect_stderr(StringIO()):
            self.assertEqual(main(['--resume', result['task_id'], '--session', 'A', '--ledger', str(self.ledger.root)]), 0)
        self.assertEqual(target.stat().st_mtime_ns, stamp)
