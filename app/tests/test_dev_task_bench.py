"""Conformidade do executor de desenvolvimento; não mede inteligência de modelos."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import dev_task_bench as bench


class DevelopmentTaskBenchTests(unittest.TestCase):
    def test_all_reference_solutions_satisfy_executable_outcomes(self):
        report = bench.run('referencia')
        self.assertEqual(report['tarefas'], 30)
        self.assertEqual(report['passaram'], 30, report['linhas'])
        self.assertEqual(len({t['id'] for t in bench.tasks()}), 30)
        self.assertEqual(bench.validate_contract(), [])

    def test_broken_solutions_are_rejected_by_functional_results(self):
        for task in bench.tasks()[:3]:
            result = bench.execute(task['inicial'], task['testes'])
            self.assertFalse(result['passou'], task['id'])
            self.assertEqual(bench.grade(task, task['inicial'], result)['notas']['funcional'], 0)

    def test_timeout_and_syntax_error_are_failures(self):
        result = bench.execute('while True: pass', 'import solution', timeout=0.1)
        self.assertFalse(result['passou'])
        self.assertEqual(result['detalhe'], 'prazo esgotado')
        self.assertFalse(bench.execute('def broken(', 'import solution')['passou'])

    def test_paid_solver_is_not_an_implicit_fallback(self):
        with self.assertRaises(SystemExit):
            bench.run('modelo')
