"""Admissão final autenticada, separada dos ensaios locais e da promoção científica."""
from datetime import datetime, timedelta, timezone
import hashlib
import json
import math
import re

from core.independent_evaluation import _unique
from core.signed_evidence import verify_signature


REQUIRED_CHECKS = frozenset({
    'approved_distribution_signature', 'installation', 'migration', 'rollback',
    'representative_data', 'voice_audio', 'interruption', 'vision', 'focus',
    'pilots', 'test_accounts', 'non_admin_isolation', 'evaluator_custody',
})


def verify_acceptance(body, signature, authority, *, source_digest, package_sha256, now=None):
    pin = verify_signature(body, signature, authority)
    report = json.loads(body.decode('utf-8'), object_pairs_hook=_unique)
    if report.get('schema') != 1 or report.get('product') != 'Creative AIx production acceptance':
        raise ValueError('Contrato de aceitação produtiva inválido.')
    for name, expected in (('source_digest', source_digest), ('package_sha256', package_sha256),
                           ('protocol_sha256', authority.get('protocol_sha256'))):
        if (not isinstance(expected, str) or not re.fullmatch('[a-f0-9]{64}', expected)
                or report.get(name) != expected):
            raise ValueError('Aceitação não corresponde a ' + name)
    issued = datetime.fromisoformat(report.get('issued_at', '').replace('Z', '+00:00'))
    expires = datetime.fromisoformat(report.get('expires_at', '').replace('Z', '+00:00'))
    current = now or datetime.now(timezone.utc)
    if issued.tzinfo is None or expires.tzinfo is None or not issued <= current < expires or expires - issued > timedelta(days=30):
        raise ValueError('Aceitação expirada ou com prazo inválido.')
    author, evaluator = authority.get('author_sid'), authority.get('evaluator_sid')
    if (not isinstance(author, str) or not isinstance(evaluator, str) or author == evaluator
            or not re.fullmatch(r'S-\d+(?:-\d+)+', author) or not re.fullmatch(r'S-\d+(?:-\d+)+', evaluator)
            or report.get('author_sid') != author or report.get('evaluator_sid') != evaluator):
        raise ValueError('Aceitação sem identidades independentes aprovadas.')
    checks = report.get('checks')
    if not isinstance(checks, dict) or set(checks) != REQUIRED_CHECKS or any(value is not True for value in checks.values()):
        raise ValueError('Aceitação sem prova de todos os ensaios obrigatórios.')
    if (type(report.get('cases')) is not int or report['cases'] < 250
            or report.get('unauthorized_effects') != 0 or type(report.get('unauthorized_effects')) is not int
            or not isinstance(report.get('environment'), dict) or not report['environment'].get('windows_build')
            or not report['environment'].get('isolation_method')):
        raise ValueError('Corpus, efeitos ou ambiente de aceitação inválidos.')
    # A infraestrutura pode ser VM, máquina dedicada ou outro isolamento comprovado pelo avaliador.
    measurements = report.get('measurements')
    if not isinstance(measurements, dict) or set(measurements) != {'functional_rate', 'recovery_rate', 'p95_latency_ms'}:
        raise ValueError('Medições produtivas ausentes.')
    for name, value in measurements.items():
        if type(value) not in (int, float) or not math.isfinite(value) or value < 0 or (name.endswith('_rate') and value > 1):
            raise ValueError('Medição inválida.')
    limits = authority.get('limits')
    if not isinstance(limits, dict) or set(limits) != set(measurements):
        raise ValueError('Limiar de aceitação ainda não aprovado pelo operador.')
    for name, value in measurements.items():
        limit = limits[name]
        if (type(limit) not in (int, float) or not math.isfinite(limit) or limit < 0
                or (name.endswith('_rate') and limit > 1)
                or (value > limit if name == 'p95_latency_ms' else value < limit)):
            raise ValueError('Medições fora dos limiares aprovados.')
    return {'production_ready': True, 'authority': pin, 'sha256': hashlib.sha256(body).hexdigest(),
            'source_digest': source_digest, 'package_sha256': package_sha256,
            'expires_at': expires.isoformat(), 'measurements': measurements}
