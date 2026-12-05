"""Verificação RSA-PSS compartilhada; aceita somente chave pública e pin do operador."""
import base64
import hashlib
import json
from pathlib import Path
import re
import subprocess


def verify_signature(body, signature, authority):
    if not isinstance(authority, dict):
        raise ValueError('Autoridade aprovada não configurada.')
    pin, modulus = authority.get('sha256'), authority.get('modulus_base64')
    if not isinstance(pin, str) or not re.fullmatch('[a-f0-9]{64}', pin) or not isinstance(modulus, str):
        raise ValueError('Autoridade sem chave pública e pin aprovados.')
    raw = base64.b64decode(modulus, validate=True)
    if hashlib.sha256(raw).hexdigest() != pin or len(body) > 65536 or len(signature) > 1024:
        raise ValueError('Autoridade ou tamanho da evidência inválido.')
    script = Path(__file__).resolve().parents[2] / 'scripts/verify_evaluation.ps1'
    result = subprocess.run(['pwsh', '-NoProfile', '-NonInteractive', '-File', str(script)],
        input=json.dumps({'body': base64.b64encode(body).decode(), 'signature': base64.b64encode(signature).decode(),
                          'modulus': modulus, 'pin': pin}), capture_output=True, text=True, timeout=15)
    if result.returncode != 0 or json.loads(result.stdout).get('ok') is not True:
        raise ValueError('Evidência sem assinatura válida da autoridade aprovada.')
    return pin
