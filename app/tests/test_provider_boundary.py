"""Toda inferência passa pelo gateway; exceções são explícitas e justificadas."""
import re
from pathlib import Path
import unittest

APP = Path(__file__).resolve().parents[1]
DIRECT = re.compile(r"\b(?:Anthropic|OpenAI|AsyncAnthropic|AsyncOpenAI)\(|create_connection\(|websockets?\.connect\("
                    r"|/chat/completions|/v1/messages|api\.anthropic\.com|api\.openai\.com/v1/live")
# Gateway (admissão, orçamento, cancelamento, fallback) e a voz em tempo real: protocolo WebSocket de áudio
# cobrado por segundo, com cota própria persistente (VoiceBudget) que falha fechada; o script só testa acesso.
ALLOWED = {'core/ai_client.py', 'core/model_provider.py', 'core/voice/live.py', 'scripts/check_live_access.py'}


class ProviderBoundaryTests(unittest.TestCase):
    def test_only_the_gateway_and_justified_live_voice_open_provider_connections(self):
        found = set()
        for path in APP.rglob('*.py'):
            rel = path.relative_to(APP).as_posix()
            if rel.startswith(('tests/', '.venv/')) or '/__pycache__/' in rel:
                continue
            if DIRECT.search(path.read_text(encoding='utf-8', errors='replace')):
                found.add(rel)
        self.assertEqual(found - ALLOWED, set())
        self.assertTrue({'core/ai_client.py', 'core/model_provider.py'} <= found)


if __name__ == '__main__':
    unittest.main()
