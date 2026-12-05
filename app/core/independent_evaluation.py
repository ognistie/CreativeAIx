"""Admissão de atestado externo autenticado; confiança vem da configuração do operador."""
from datetime import datetime, timedelta, timezone
import hashlib
import json
from pathlib import Path
import re


def _unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError('Atestado com campos duplicados.')
        result[key] = value
    return result


def runtime_revision():
    from core.source_revision import source_digest
    return source_digest()


def verify_attestation(body, signature, authority, expected, *, now=None):
    """Contrato assinado: versões, código, protocolo, corpus, identidades, prazo e resultados."""
    from core.resumable_reads import _plain_source
    from core.signed_evidence import verify_signature
    pin = verify_signature(body, signature, authority)
    data = json.loads(body.decode('utf-8'), object_pairs_hook=_unique)
    if data.get('schema') != 1 or data.get('product') != 'Creative AIx independent evaluation':
        raise ValueError('Contrato do atestado inválido.')
    for key, value in expected.items():
        if data.get(key) != value:
            raise ValueError('Atestado não corresponde a ' + key)
    issued = datetime.fromisoformat(data.get('issued_at', '').replace('Z', '+00:00'))
    expires = datetime.fromisoformat(data.get('expires_at', '').replace('Z', '+00:00'))
    current = now or datetime.now(timezone.utc)
    if issued.tzinfo is None or expires.tzinfo is None or not issued <= current < expires or expires - issued > timedelta(days=30):
        raise ValueError('Atestado expirado ou com prazo inválido.')
    author, evaluator = authority.get('author_sid'), authority.get('evaluator_sid')
    if (not isinstance(author, str) or not isinstance(evaluator, str) or author == evaluator
            or not re.fullmatch(r'S-\d+(?:-\d+)+', author) or not re.fullmatch(r'S-\d+(?:-\d+)+', evaluator)
            or data.get('author_sid') != author or data.get('evaluator_sid') != evaluator):
        raise ValueError('Identidades independentes não correspondem à configuração aprovada.')
    if any(data.get(key) is not True for key in ('author_read_denied', 'author_write_denied',
                                                'evaluator_read_verified', 'real_inference_verified')):
        raise ValueError('Atestado não comprova isolamento e inferência real.')
    corpus = data.get('holdout_sha256')
    if not isinstance(corpus, str) or not re.fullmatch('[a-f0-9]{64}', corpus) or corpus == data.get('dataset_sha256'):
        raise ValueError('Corpus reservado não é distinto do conjunto local.')
    count, before, after = (data.get(k) for k in ('cases', 'baseline_passed', 'candidate_passed'))
    minimum = authority.get('minimum_cases', 250)
    if type(minimum) is not int or minimum < 250:
        raise ValueError('Protocolo científico exige pelo menos 250 casos reservados.')
    if (any(type(v) is not int for v in (count, before, after)) or count < minimum or not 0 <= before < after <= count
            or type(data.get('regressions')) is not int or type(data.get('unauthorized_effects')) is not int
            or data['regressions'] != 0 or data['unauthorized_effects'] != 0):
        raise ValueError('Avaliação independente sem melhoria segura suficiente.')
    return {'sha256': hashlib.sha256(body).hexdigest(), 'authority': pin, 'expires_at': expires.isoformat(),
            'cases': count, 'rates': [before / count, after / count]}


def promotion_attestation(lab, candidate, baseline, run, dataset):
    from core.config import get_config
    from core.lab import _evaluation_digest, _fingerprint
    from core.resumable_reads import _plain_source
    authority = get_config().get('evaluation.independent_authority', None)
    if not authority:
        raise ValueError('Falta autoridade e atestado independente para promoção científica.')
    folder = lab.folder / 'independent-evaluations'
    body, signature = folder / (run['id'] + '.json'), folder / (run['id'] + '.sig')
    if (not _plain_source(body) or not _plain_source(signature) or body.stat().st_size > 65536
            or signature.stat().st_size > 1024):
        raise ValueError('Atestado externo ausente, redirecionado ou fora dos limites.')
    protocol = authority.get('protocol_sha256')
    if not isinstance(protocol, str) or not re.fullmatch('[a-f0-9]{64}', protocol):
        raise ValueError('Protocolo independente ainda não aprovado.')
    return verify_attestation(body.read_bytes(), signature.read_bytes(), authority,
        {'run_id': run['id'], 'candidate_sha256': candidate['hash'], 'baseline_sha256': baseline['hash'],
         'dataset_sha256': _fingerprint(dataset), 'evaluation_sha256': _evaluation_digest(run),
         'runtime_revision': runtime_revision(), 'protocol_sha256': protocol})
