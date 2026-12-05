"""MCP usa a fronteira de memória, não a leitura irrestrita do editor."""
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from core.brain_store import BrainStore
from core.memory_types import access_scope
import mcp_server


class McpMemoryScopeTests(unittest.TestCase):
    def test_expired_and_private_notes_are_not_exported_through_mcp(self):
        with TemporaryDirectory() as root:
            base, personal = Path(root) / 'base', Path(root) / 'personal'
            base.mkdir(); personal.mkdir()
            expired = base / '30 Refs/Expirada.md'; expired.parent.mkdir()
            expired.write_text('---\nvalid_until: 2000-01-01\n---\nplanilha confidencial expirada', encoding='utf-8')
            private = personal / '30 Refs/Privada.md'; private.parent.mkdir()
            private.write_text('planilha confidencial pessoal sem consentimento', encoding='utf-8')
            store = BrainStore(base, personal)
            self.addCleanup(store.close)
            self.assertIn('expirada', store.read('30 Refs/Expirada.md'))
            with patch.object(mcp_server, '_brain', return_value=SimpleNamespace(store=store)), access_scope(None):
                for path in ('30 Refs/Expirada.md', '30 Refs/Privada.md'):
                    with self.assertRaises(ValueError):
                        mcp_server.call_tool('brain_read', {'path': path})
                found = mcp_server.call_tool('brain_search', {'query': 'confidencial'})
                self.assertEqual(found, 'Nenhuma nota encontrada.')
