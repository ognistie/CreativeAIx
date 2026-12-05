"""Medição local limitada do FTS transitório; não representa latência/p95 do produto.

Reproduzir com .venv/Scripts/python.exe -m unittest discover -s app/tests
-p test_memory_consolidation_cost.py -v. Resultados numéricos saem como JSON no stdout.
"""
import json
from pathlib import Path
from statistics import mean
import sys
import tempfile
from time import perf_counter
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from core.brain_store import BrainStore


def measure_transient_fts(counts=(100, 300), *, repeats=5):
    """Uma primeira consulta e cinco repetições, incluindo leitura, filtro e reconstrução FTS."""
    reports = []
    with tempfile.TemporaryDirectory(prefix='memory-cost-') as temporary:
        for count in counts:
            root = Path(temporary) / str(count)
            notes = root / 'Notas'
            notes.mkdir(parents=True)
            for index in range(count):
                metadata = ('---\nvalid_until: 2000-01-01\n---\n' if index % 4 == 0 else
                            '---\nmemory_kind: episodica\n---\n' if index % 4 == 1 else '')
                body = metadata + '# planilha mensal relatorio\n' + 'dados mensais ' * 100
                (notes / f'{index:04}.md').write_bytes(body[:1024].encode('ascii'))
            store = BrainStore(root)
            samples = []
            try:
                for _ in range(repeats + 1):
                    started = perf_counter()
                    rows = store.search_memory('planilha mensal relatorio', limit=5)
                    samples.append((perf_counter() - started) * 1000)
                    if len(rows) != 5 or any(int(Path(row['rel']).stem) % 4 < 2 for row in rows):
                        raise AssertionError('Corpus inelegível participou dos resultados.')
                reports.append({'notes': count, 'corpus_bytes': count * 1024,
                                'eligible_notes': sum(index % 4 >= 2 for index in range(count)),
                                'first_ms': round(samples[0], 3),
                                'repeats_ms': [round(sample, 3) for sample in samples[1:]],
                                'mean_repeat_ms': round(mean(samples[1:]), 3),
                                'min_repeat_ms': round(min(samples[1:]), 3),
                                'max_repeat_ms': round(max(samples[1:]), 3)})
            finally:
                store.close()
    return {'method': 'perf_counter; first + 5 repeats; transient FTS rebuilt every call',
            'query': 'planilha mensal relatorio', 'limit': 5, 'reports': reports,
            'limits': 'Corpus ASCII sintético local; geração excluída; sem p95 ou alegação de latência de produto.'}


class MemoryTransientCost(unittest.TestCase):
    def test_bounded_synthetic_corpus(self):
        report = measure_transient_fts()
        self.assertEqual([row['eligible_notes'] for row in report['reports']], [50, 150])
        print('\nMEMORY_FTS_SYNTHETIC=' + json.dumps(report, ensure_ascii=True), flush=True)


if __name__ == '__main__':
    unittest.main()
