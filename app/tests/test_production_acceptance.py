"""Assinatura real efêmera e provas negativas; não representam aceitação de produção."""
import base64
from copy import deepcopy
from datetime import datetime, timedelta, timezone
import hashlib
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from core.production_acceptance import REQUIRED_CHECKS, verify_acceptance


class ProductionAcceptanceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from core.host_tools import require_powershell7
        pwsh = require_powershell7()
        cls.now = datetime.now(timezone.utc)
        cls.report = {'schema': 1, 'product': 'Creative AIx production acceptance',
            'source_digest': 'a' * 64, 'package_sha256': 'b' * 64, 'protocol_sha256': 'c' * 64,
            'issued_at': (cls.now - timedelta(minutes=1)).isoformat(),
            'expires_at': (cls.now + timedelta(days=1)).isoformat(),
            'author_sid': 'S-1-5-21-1-1001', 'evaluator_sid': 'S-1-5-21-1-1002',
            'cases': 250, 'unauthorized_effects': 0,
            'environment': {'windows_build': 'fixture', 'isolation_method': 'fixture-local-accounts'},
            'checks': {key: True for key in REQUIRED_CHECKS},
            'measurements': {'functional_rate': 0.99, 'recovery_rate': 0.98, 'p95_latency_ms': 1000}}
        cls.body = json.dumps(cls.report).encode()
        with TemporaryDirectory() as temporary:
            script = Path(temporary) / 'sign.ps1'
            script.write_text('''$body=[Text.Encoding]::UTF8.GetBytes([Console]::In.ReadToEnd())
$rsa=[Security.Cryptography.RSA]::Create(2048)
try { @{ modulus=[Convert]::ToBase64String($rsa.ExportParameters($false).Modulus);
signature=[Convert]::ToBase64String($rsa.SignData($body,[Security.Cryptography.HashAlgorithmName]::SHA256,
[Security.Cryptography.RSASignaturePadding]::Pss)) } | ConvertTo-Json -Compress
} finally { $rsa.Dispose() }
''', encoding='utf-8')
            result = subprocess.run([pwsh, '-NoProfile', '-NonInteractive', '-File', str(script)],
                                    input=cls.body.decode(), capture_output=True, text=True, timeout=15, check=True)
        signed = json.loads(result.stdout)
        cls.signature = base64.b64decode(signed['signature'])
        cls.authority = {'modulus_base64': signed['modulus'],
            'sha256': hashlib.sha256(base64.b64decode(signed['modulus'])).hexdigest(),
            'protocol_sha256': 'c' * 64, 'author_sid': cls.report['author_sid'],
            'evaluator_sid': cls.report['evaluator_sid'],
            'limits': {'functional_rate': 0.95, 'recovery_rate': 0.95, 'p95_latency_ms': 2000}}

    def verify(self, body=None, authority=None, **kwargs):
        return verify_acceptance(body or self.body, self.signature, authority or self.authority,
            source_digest='a' * 64, package_sha256='b' * 64, now=kwargs.get('now', self.now))

    def test_real_signature_with_exact_candidate_package_protocol_and_limits(self):
        self.assertTrue(self.verify()['production_ready'])

    def test_changed_body_and_unapproved_key_cannot_grant_acceptance(self):
        with self.assertRaises(ValueError):
            self.verify(self.body + b' ')
        with self.assertRaises(ValueError):
            self.verify(authority={**self.authority, 'sha256': 'f' * 64})
        with self.assertRaises(ValueError):
            verify_acceptance(self.body, self.signature, None, source_digest='a' * 64, package_sha256='b' * 64)

    def test_semantic_omissions_regressions_and_wrong_package_fail_closed(self):
        variants = []
        for key, value in (('cases', 249), ('unauthorized_effects', 1), ('package_sha256', 'd' * 64),
                           ('source_digest', 'd' * 64), ('evaluator_sid', self.report['author_sid'])):
            variants.append({**deepcopy(self.report), key: value})
        for key in REQUIRED_CHECKS:
            report = deepcopy(self.report)
            report['checks'][key] = False
            variants.append(report)
        for key, value in (('functional_rate', .8), ('recovery_rate', .8), ('p95_latency_ms', 9000)):
            report = deepcopy(self.report)
            report['measurements'][key] = value
            variants.append(report)
        with patch('core.production_acceptance.verify_signature', return_value='fixture-semantic-only'):
            for report in variants:
                with self.subTest(report=report), self.assertRaises(ValueError):
                    self.verify(json.dumps(report).encode())

    def test_expiry_and_operator_thresholds_are_required(self):
        with self.assertRaises(ValueError):
            self.verify(now=self.now + timedelta(days=2))
        with self.assertRaises(ValueError):
            self.verify(authority={**self.authority, 'limits': {}})
