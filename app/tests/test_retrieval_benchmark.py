"""G3: benchmark offline lexical x BM25 x RRF no corpus PT-BR de desenvolvimento (sem custo, sem embeddings)."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import retrieval_benchmark as bench  # noqa: E402


class RetrievalBenchmarkTests(unittest.TestCase):
    def test_rrf_fuses_by_reciprocal_rank(self):
        self.assertEqual(bench.rrf([["a", "b", "c"], ["b", "c", "a"]])[0], "b")
        self.assertEqual(bench.rrf([["x"], []]), ["x"])
        self.assertEqual(bench.rrf([]), [])

    def test_benchmark_runs_on_factory_vault_and_keeps_quality_floor(self):
        report = bench.run()
        self.assertEqual(report["consultas"], 30)
        for name, m in report["resultados"].items():
            for key in ("recall@1", "recall@3", "mrr"):
                self.assertTrue(0 <= m[key] <= 1, (name, key))
        # Piso de regressão do ranker em produção (medido em 2026-12-04: R@1 0,90, MRR 0,90)
        self.assertGreaterEqual(report["resultados"]["atual"]["recall@1"], 0.85)
        self.assertGreaterEqual(report["resultados"]["atual"]["mrr"], 0.85)


if __name__ == "__main__":
    unittest.main()
