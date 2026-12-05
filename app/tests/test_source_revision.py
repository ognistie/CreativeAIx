"""Atestações deixam de valer quando qualquer fonte avaliada muda, no mesmo processo."""
from pathlib import Path
import sys
from unittest import TestCase
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from core.independent_evaluation import runtime_revision
from core.lab import _engine_revision
from core.source_revision import source_digest


class SourceRevision(TestCase):
    def test_all_consumers_bind_the_same_sources_without_stale_cache(self):
        original = Path.read_bytes
        before = source_digest()
        self.assertEqual(_engine_revision(), before)
        self.assertEqual(runtime_revision(), before)
        for relative in ('core/brain.py', 'core/context_engine.py', 'agents/chat_agent.py',
                         'desktop/controller.py', 'core/lab.py', 'core/knowledge_context.py'):
            with self.subTest(relative=relative):
                def read(path):
                    data = original(path)
                    return data + b'\n# revision probe\n' if path.as_posix().endswith(relative) else data
                with patch.object(Path, 'read_bytes', read):
                    after = runtime_revision()
                    self.assertNotEqual(after, before)
                    self.assertEqual(_engine_revision(), after)
                self.assertEqual(_engine_revision(), before)
