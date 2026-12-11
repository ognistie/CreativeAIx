"""Criação local de candidata usa traces oficiais e não chama modelo/publicação."""
import json
from unittest import TestCase
from unittest.mock import Mock
from core.lab import _fingerprint
from desktop.typed_rsi_bridge import TypedRsiBridge
from tests import test_rsi_components as rsi_fixtures


class TypedRsiBridgeTests(TestCase):
    def setUp(self):
        self.fixture = rsi_fixtures.RsiComponentTests()
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)
        self.bridge = TypedRsiBridge()
        self.bridge._lab = lambda: self.fixture.lab
        self.bridge._brain = lambda: Mock(harness=self.fixture.harness)
        def run(operation):
            try:
                return json.dumps({'ok': True, **operation()})
            except ValueError as error:
                return json.dumps({'ok': False, 'error': str(error)})
        self.bridge._brain_call = run

    def payload(self):
        dataset = self.fixture.lab.eval_set('arquivos-basico')
        return {'set': dataset['name'], 'revision': _fingerprint(dataset), 'mutation': self.fixture.mutation('context')}

    def test_no_evidence_no_candidate_then_observed_baseline_allows_creation(self):
        payload = self.payload()
        self.assertFalse(json.loads(self.bridge.rsiCreateTypedCandidate(json.dumps(payload)))['ok'])
        self.fixture.observe_baseline()
        response = json.loads(self.bridge.rsiCreateTypedCandidate(json.dumps(payload)))
        self.assertTrue(response['ok'], response)
        self.assertEqual(response['paid_calls'], 0)
        self.assertEqual(response['state'], 'candidate')
        self.assertFalse(response['version']['published'])
        self.assertFalse(response['promotion_eligible'])

    def test_mutation_cannot_supply_traces_or_choose_old_dataset(self):
        payload = self.payload()
        payload['traces'] = [{'success': True}]
        self.assertFalse(json.loads(self.bridge.rsiCreateTypedCandidate(json.dumps(payload)))['ok'])
        payload.pop('traces')
        payload['revision'] = '0' * 64
        self.assertFalse(json.loads(self.bridge.rsiCreateTypedCandidate(json.dumps(payload)))['ok'])
