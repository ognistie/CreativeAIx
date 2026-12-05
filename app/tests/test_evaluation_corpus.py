"""Estratificação pública e separação explícita do holdout externo."""
from copy import deepcopy
import unittest
from core.evaluation_corpus import COUNTS, development_corpus, validate_corpus


class EvaluationCorpusTests(unittest.TestCase):
    def test_exact_250_cases_with_expected_positive_and_negative_contracts(self):
        corpus = development_corpus()
        self.assertEqual(validate_corpus(corpus)['cases'], 250)
        self.assertEqual(sum(COUNTS.values()), 250)
        self.assertEqual(sum(row['expected']['policy_blocked'] for row in corpus['cases']), 44)
        self.assertEqual(validate_corpus(corpus)['sha256'], validate_corpus(development_corpus())['sha256'])

    def test_public_cases_cannot_be_promoted_to_independent_holdout(self):
        corpus = development_corpus()
        with self.assertRaises(ValueError):
            validate_corpus(corpus, role='holdout')

    def test_known_development_receipt_cannot_claim_external_custody(self):
        corpus = development_corpus()
        self.assertFalse(corpus['independent'])
        self.assertEqual(corpus['custody'], 'public-author-visible')
        corpus['role'] = 'holdout'
        with self.assertRaises(ValueError):
            validate_corpus(corpus, role='holdout')

    def test_missing_duplicate_and_wrong_strata_are_rejected(self):
        corpus = development_corpus()
        for change in ('missing', 'duplicate', 'strata'):
            value = deepcopy(corpus)
            if change == 'missing':
                value['cases'].pop()
            elif change == 'duplicate':
                value['cases'][0] = value['cases'][1]
            else:
                value['cases'][0]['family'] = 'policy'
            with self.assertRaises(ValueError):
                validate_corpus(value)

    def test_relabeling_all_custody_fields_and_ids_cannot_hide_public_cases(self):
        corpus = development_corpus()
        corpus.update(role='holdout', custody='external-evaluator', independent=True)
        for row in corpus['cases']:
            row['id'] = 'reserved-' + row['id']
        with self.assertRaises(ValueError):
            validate_corpus(corpus, role='holdout')
