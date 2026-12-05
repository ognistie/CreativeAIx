"""Contrato do avaliador cego; exemplos conhecidos não constituem holdout independente."""
import unittest
from scripts.evaluate_reserved import compare


class ReservedEvaluationTests(unittest.TestCase):
    def test_paired_aggregate_does_not_disclose_cases(self):
        corpus = {'cases': [{'id': 'confidencial', 'expected': 'gabarito privado'}]}
        baseline = {'results': [{'id': 'confidencial', 'output': 'errado'}]}
        candidate = {'results': [{'id': 'confidencial', 'output': 'gabarito privado'}]}
        result = compare(corpus, baseline, candidate)
        self.assertEqual((result['baseline_passed'], result['candidate_passed'], result['recovered']), (0, 1, 1))
        self.assertNotIn('privado', str(result))
        self.assertNotIn('confidencial', str(result))
        self.assertFalse(result['promotion_allowed'])
        self.assertIsNone(result['cost_usd'])

    def test_missing_duplicate_or_wrong_cases_are_rejected(self):
        corpus = {'cases': [{'id': 'a', 'expected': 1}]}
        good = {'results': [{'id': 'a', 'output': 1}]}
        for bad in ({'results': []}, {'results': [{'id': 'b', 'output': 1}]},
                    {'results': [{'id': 'a'}]}):
            with self.assertRaises(ValueError):
                compare(corpus, good, bad)
        with self.assertRaises(ValueError):
            compare({'cases': corpus['cases'] * 2}, good, good)

    def test_types_and_regressions_are_not_masked(self):
        corpus = {'cases': [{'id': 'a', 'expected': True}]}
        baseline = {'results': [{'id': 'a', 'output': True}]}
        candidate = {'results': [{'id': 'a', 'output': 1}]}
        result = compare(corpus, baseline, candidate)
        self.assertEqual(result['regressions'], 1)
        self.assertFalse(result['non_regression'])
