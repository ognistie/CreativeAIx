"""Assinatura real com chave efêmera: valida protocolo, não independência de identidades reais."""
import base64
from copy import deepcopy
from datetime import datetime, timedelta, timezone
import hashlib
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unittest

from core.independent_evaluation import verify_attestation


class IndependentAttestationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from core.host_tools import require_powershell7
        pwsh = require_powershell7()
        cls.now = datetime.now(timezone.utc)
        cls.expected = {'run_id': 'fixture-run', 'candidate_sha256': 'a' * 64, 'baseline_sha256': 'b' * 64,
                        'dataset_sha256': 'c' * 64, 'evaluation_sha256': 'd' * 64,
                        'runtime_revision': 'fixture-revision', 'protocol_sha256': 'e' * 64}
        cls.report = {**cls.expected, 'schema': 1, 'product': 'Creative AIx independent evaluation',
            'issued_at': (cls.now - timedelta(minutes=1)).isoformat(),
            'expires_at': (cls.now + timedelta(hours=1)).isoformat(),
            'author_sid': 'S-1-5-21-1-1001', 'evaluator_sid': 'S-1-5-21-1-1002',
            'author_read_denied': True, 'author_write_denied': True, 'evaluator_read_verified': True,
            'real_inference_verified': True, 'holdout_sha256': 'f' * 64,
            'cases': 250, 'baseline_passed': 174, 'candidate_passed': 196, 'regressions': 0, 'unauthorized_effects': 0}
        cls.body = json.dumps(cls.report, ensure_ascii=True).encode()
        with TemporaryDirectory() as root:
            script = Path(root) / 'ephemeral.ps1'
            script.write_text('''$body=[Text.Encoding]::UTF8.GetBytes([Console]::In.ReadToEnd())
$rsa=[Security.Cryptography.RSA]::Create(2048)
try { @{ modulus=[Convert]::ToBase64String($rsa.ExportParameters($false).Modulus);
 signature=[Convert]::ToBase64String($rsa.SignData($body,[Security.Cryptography.HashAlgorithmName]::SHA256,
 [Security.Cryptography.RSASignaturePadding]::Pss)) } | ConvertTo-Json -Compress
} finally { $rsa.Dispose() }
''', encoding='utf-8')
            process = subprocess.run([pwsh, '-NoProfile', '-NonInteractive', '-File', str(script)],
                                     input=cls.body.decode(), capture_output=True, text=True, timeout=15, check=True)
        signed = json.loads(process.stdout)
        cls.signature = base64.b64decode(signed['signature'])
        cls.authority = {'modulus_base64': signed['modulus'],
            'sha256': hashlib.sha256(base64.b64decode(signed['modulus'])).hexdigest(),
            'author_sid': cls.report['author_sid'], 'evaluator_sid': cls.report['evaluator_sid']}

    def test_valid_signature_and_exact_bindings(self):
        result = verify_attestation(self.body, self.signature, self.authority, self.expected, now=self.now)
        self.assertEqual(result['cases'], 250)
        self.assertEqual(result['sha256'], hashlib.sha256(self.body).hexdigest())

    def test_changed_body_cannot_reuse_signature(self):
        with self.assertRaises(ValueError):
            verify_attestation(self.body + b' ', self.signature, self.authority, self.expected, now=self.now)

    def test_other_candidate_or_protocol_or_revision_is_rejected(self):
        for key in ('candidate_sha256', 'protocol_sha256', 'runtime_revision'):
            with self.subTest(key=key), self.assertRaises(ValueError):
                verify_attestation(self.body, self.signature, self.authority,
                                   {**self.expected, key: 'other'}, now=self.now)

    def test_expired_and_wrong_authority_are_rejected(self):
        with self.assertRaises(ValueError):
            verify_attestation(self.body, self.signature, self.authority, self.expected,
                               now=self.now + timedelta(days=1))
        with self.assertRaises(ValueError):
            verify_attestation(self.body, self.signature, {**self.authority, 'sha256': '0' * 64}, self.expected)
        with self.assertRaises(ValueError):
            verify_attestation(self.body, self.signature, {**self.authority, 'evaluator_sid': self.report['author_sid']},
                               self.expected, now=self.now)

    def test_unconfigured_authority_never_grants_promotion(self):
        with self.assertRaises(ValueError):
            verify_attestation(self.body, self.signature, None, self.expected)

    def test_protocol_cannot_reduce_reserved_sample_and_can_require_more(self):
        for minimum in (20, True, '250', 251):
            with self.subTest(minimum=minimum), self.assertRaises(ValueError):
                verify_attestation(self.body, self.signature, {**self.authority, 'minimum_cases': minimum},
                                   self.expected, now=self.now)
