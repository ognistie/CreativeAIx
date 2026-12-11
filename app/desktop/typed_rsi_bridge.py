"""Candidata RSI declarativa: criação local não executa avaliação nem promove."""
import json


class TypedRsiBridge:
    def rsiCreateTypedCandidate(self, payload: str) -> str:
        def create():
            from core.lab import _fingerprint
            from core.rsi import ScientificMemory
            from core.rsi_components import parse_mutation, compile_instructions, register
            if not isinstance(payload, str) or len(payload) > 16000:
                raise ValueError('Proposta inválida ou longa demais.')
            data = json.loads(payload)
            if not isinstance(data, dict) or set(data) != {'mutation', 'set', 'revision'}:
                raise ValueError('Informe somente mutation, set e revision.')
            mutation = parse_mutation(data['mutation'])
            lab = self._lab()
            with lab._lock:
                dataset = lab.eval_set(data['set'])
                revision = _fingerprint(dataset)
                if data['revision'] != revision or dataset['agent'] != mutation.agent:
                    raise ValueError('Conjunto mudou ou pertence a outro agente. Reabra a revisão atual.')
                baseline = next((v for v in lab.versions(mutation.agent, self._brain().harness)
                                 if v['id'] == mutation.baseline and v.get('published')), None)
                if baseline is None:
                    raise ValueError('Selecione a versão publicada atual como baseline.')
                traces = lab.development_results(revision, baseline['id'])
                if not traces:
                    raise ValueError('Avalie a baseline no conjunto de desenvolvimento antes de propor uma candidata.')
                instructions = compile_instructions(mutation, baseline)
                candidate = lab.create_variant(mutation.agent, baseline['id'], instructions,
                                               note='RSI: ' + mutation.category)
                try:
                    component = register(lab, candidate, baseline, mutation, dataset, traces)
                except Exception:
                    lab.archive(candidate['id'], True, self._brain().harness)
                    raise
                record = ScientificMemory(lab).add({'agent': mutation.agent, 'dataset_hash': revision,
                    'hypothesis_fp': _fingerprint(mutation.model_dump()), 'objective': mutation.hypothesis,
                    'category': mutation.category, 'candidate': candidate['id'], 'baseline': baseline['id'],
                    'origin': 'operador local', 'result': 'candidata, aguardando avaliação pareada',
                    'evidence_count': len(traces)})
                return {'version': candidate, 'component': {'category': mutation.category,
                    'digest': component['digest'], 'evidence_count': len(traces)}, 'scientific_record': record,
                    'state': 'candidate', 'paid_calls': 0, 'promotion_eligible': False}
        return self._brain_call(create)
