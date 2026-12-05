"""Checkout preservado; distribuição escreve estado na geração selecionada."""
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from core.runtime_paths import managed_root, state_path


class ManagedRuntimePathsTests(unittest.TestCase):
    def test_checkout_paths_remain_unchanged(self):
        with patch.dict(os.environ, {}, clear=True):
            self.assertIsNone(managed_root())
            self.assertEqual(state_path('memory/tasks', Path('legacy/tasks')), Path('legacy/tasks'))

    def test_network_missing_release_and_traversal_are_refused(self):
        with TemporaryDirectory() as root:
            with patch.dict(os.environ, {'CREATIVE_AIX_DATA_DIR': root, 'CREATIVE_AIX_RELEASE_ID': 'f' * 64}):
                self.assertEqual(state_path('memory/tasks', ''), Path(root) / 'memory/tasks')
                for path in ('../outside', 'x/../../outside', 'x\\..\\..\\outside', '/absolute', 'C:/outside'):
                    with self.assertRaises(ValueError):
                        state_path(path, '')
            with patch.dict(os.environ, {'CREATIVE_AIX_DATA_DIR': root, 'CREATIVE_AIX_RELEASE_ID': ''}):
                with self.assertRaises(ValueError):
                    managed_root()
            with patch.dict(os.environ, {'CREATIVE_AIX_DATA_DIR': '\\\\server\\share', 'CREATIVE_AIX_RELEASE_ID': 'f' * 64}):
                with self.assertRaises(ValueError):
                    managed_root()

    def test_actual_app_modules_write_to_managed_generation(self):
        with TemporaryDirectory() as root:
            env = {**os.environ, 'CREATIVE_AIX_DATA_DIR': root, 'CREATIVE_AIX_RELEASE_ID': 'f' * 64,
                   'PYTHONPATH': str(Path(__file__).resolve().parents[1]), 'PYTHONUTF8': '1'}
            code = '''from core.runtime_paths import configure_managed_environment
configure_managed_environment()
from core.task_ledger import get_ledger, ROOT
from core.session import SESSIONS_DIR
from desktop.history_store import HISTORY_FILE, new_execution, append
from core.user_settings import PATH
import json
get_ledger().begin('signed-runtime-fixture', 'fixture')
append(new_execution('fixture'))
print(json.dumps({'ledger':str(ROOT),'sessions':str(SESSIONS_DIR),'history':str(HISTORY_FILE),'settings':str(PATH)}))
'''
            result = subprocess.run([sys.executable, '-c', code], env=env, capture_output=True,
                                    encoding='utf-8', timeout=30, check=True)
            paths = json.loads(result.stdout)
            self.assertTrue(all(Path(path).is_relative_to(Path(root)) for path in paths.values()))
            self.assertTrue((Path(root) / 'memory/tasks/signed-runtime-fixture.jsonl').is_file())
            self.assertTrue(Path(paths['history']).is_file())
