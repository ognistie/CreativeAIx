"""Relatório de latência sobre corpus sintético: nunca lê o histórico pessoal."""
import importlib.util
from pathlib import Path
import unittest

SPEC = importlib.util.spec_from_file_location('latency_report', Path(__file__).resolve().parents[1] / 'scripts' / 'latency_report.py')
latency = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(latency)


def corpus():
    rows = []
    for index in range(20):
        rows.append({'task': 'abrir o bloco de notas', 'started_at': f'2026-12-0{1 + index % 5}T10:00:00',
                     'duration_ms': (index + 1) * 1000, 'success': index != 0,
                     'metrics': {'api_calls': 1, 'llm_ms': 500,
                                 'by_model': {'sonnet': {'calls': 1, 'ms': 400 + index, 'cost_usd': 0.001}}},
                     'tools': {'open_app': {'calls': 1, 'ms': 100 * (index + 1), 'failures': int(index == 0)}},
                     'timing': {'resolve': 10, 'maestro': 0, 'agent_plan': 20, 'steps': 900}})
    rows.append({'task': 'abrir algo simulado', 'started_at': '2026-12-01T00:00:00', 'duration_ms': 999999, 'dry_run': True})
    return rows


class LatencyReportTests(unittest.TestCase):
    def test_percentiles_use_nearest_rank_over_the_sample(self):
        values = [float(v) for v in range(1, 21)]
        self.assertEqual(latency.pct(values, .5), 11.0)
        self.assertEqual(latency.pct(values, .95), 19.0)
        self.assertEqual(latency.pct([], .95), 0.0)

    def test_report_groups_by_kind_model_and_tool_and_ignores_simulations(self):
        text = latency.report(corpus())
        self.assertIn('20 execucoes', text)
        self.assertRegex(text, r'abrir app/site\s+20\s+10\.5s\s+19\.0s\s+1\.0\s+95%')
        self.assertRegex(text, r'sonnet\s+20\s+410\s+418\s+0\.0200')
        self.assertRegex(text, r'open_app\s+20\s+1050\s+1900\s+1')

    def test_period_and_last_filters(self):
        self.assertIn('4 execucoes', latency.report(corpus(), since='2026-12-05'))
        self.assertIn('3 execucoes', latency.report(corpus(), last=3))
        self.assertEqual(latency.report([], since='2026'), 'Sem execucoes no periodo.')


if __name__ == '__main__':
    unittest.main()
