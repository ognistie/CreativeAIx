"""Runner pago: valida recursos e orçamento com planejador local de fixture, sem API."""
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from scripts.qualify_paid_runtime import main


class PaidQualificationTests(unittest.TestCase):
    def test_real_executor_and_sqlite_backup_close_before_temporary_cleanup(self):
        def fixture_plan(goal, session, **kwargs):
            if goal.startswith('Crie a pasta'):
                action, params, agent = 'create_folder', {'path': re.findall(r'"([^"]+)"', goal)[0]}, 'FILE'
            elif 'copie' in goal:
                root = Path(re.findall(r'"([^"]+)"', goal)[0])
                action, params, agent = 'copy_file', {'source': str(root / 'origem.txt'), 'destination': str(root / 'copia.txt')}, 'FILE'
            else:
                action, agent = 'create_workbook', 'DATA'
                params = {'manifest': {'name': 'fixture', 'sheets': [{'title': 'Dados', 'rows': [['Produto', 'Quantidade'], ['café', 3]]}]}}
            return {'goal': goal, 'session': session, 'plan': {'subtasks': [
                {'agent': agent, 'task': goal, 'steps': [{'action': action, 'params': params}]}]}}
        with TemporaryDirectory() as temporary, patch('core.headless.compile_goal', side_effect=fixture_plan), \
             patch('dotenv.load_dotenv'):
            output = Path(temporary) / 'report'
            self.assertEqual(main(['--budget-usd', '.1', '--output', str(output)]), 0)
            report = json.loads((output / 'results.json').read_text(encoding='utf-8'))
            self.assertTrue(report['passed'])
            self.assertEqual(report['admitted_calls'], 0)
            # A saída pode ser removida no mesmo processo: backup não mantém handle aberto no Windows.
            (output / 'budget.sqlite3').unlink()

    def test_unauthorized_cap_is_rejected_before_provider_initialization(self):
        with patch('dotenv.load_dotenv') as loader:
            for amount in ('3.01', '0', '-1', 'nan', 'inf'):
                with self.assertRaises(ValueError):
                    main(['--budget-usd', amount, '--output', 'unused-output'])
            loader.assert_not_called()
