"""Catálogo de capacidades e as capacidades multimodais da Conversa (ver imagem, ler PPTX).

Antes: imagem anexada era recusada como "binário" mesmo com modelo que enxerga; .pptx não era lido; a Conversa não
tinha fonte real para dizer o que o app faz (negava o que existe ou prometia o que não existe).
"""
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from core import capabilities as C
from core.chat_tools import ReadScope, ToolError, read_image, read_text

SCRATCH = Path(__file__).resolve().parents[1] / "memory"   # ignorado pelo git; fora do AppData (protegido)
# PNG 1x1 válido
PNG = bytes.fromhex("89504e470d0a1a0a0000000d4948445200000001000000010806000000"
                    "1f15c4890000000d49444154789c6360000002000001e221bc330000000049454e44ae426082")


def statuses(model, **flags):
    with patch("core.egress.offline", return_value=flags.get("offline", False)), \
            patch.object(C, "_cli", return_value=flags.get("cli", True)):
        return {c.key: c for c in C.catalog(model)}


class CatalogComesFromRealSignals(unittest.TestCase):
    def test_every_capability_has_a_known_state_and_a_reason_when_missing(self):
        rows = statuses("claude-sonnet-5")
        self.assertGreaterEqual(len(rows), 10)
        for c in rows.values():
            self.assertIn(c.status, (C.AVAILABLE, C.NOT_CONFIGURED, C.NOT_AUTHORIZED, C.NOT_IMPLEMENTED))
            if c.status != C.AVAILABLE:
                self.assertTrue(c.reason, c.key)
            else:
                self.assertTrue(c.how, c.key)

    def test_offline_turns_web_into_not_authorized(self):
        self.assertEqual(statuses("claude-sonnet-5")["busca_web"].status, C.AVAILABLE)
        web = statuses("claude-sonnet-5", offline=True)["busca_web"]
        self.assertEqual((web.status, web.reason), (C.NOT_AUTHORIZED, "modo offline ligado"))

    def test_provider_without_server_tools_or_images(self):
        rows = statuses("deepseek:deepseek-chat")
        self.assertEqual(rows["busca_web"].status, C.NOT_CONFIGURED)
        self.assertEqual(rows["ver_imagens"].status, C.NOT_CONFIGURED)
        self.assertEqual(statuses("claude-sonnet-5")["ver_imagens"].status, C.AVAILABLE)

    def test_missing_cli_is_not_configured(self):
        self.assertEqual(statuses("claude-sonnet-5", cli=False)["cli_codex"].status, C.NOT_CONFIGURED)

    def test_image_generation_is_honestly_not_implemented(self):
        self.assertEqual(statuses("claude-sonnet-5")["gerar_imagens"].status, C.NOT_IMPLEMENTED)

    def test_prompt_block_separates_available_from_missing(self):
        with patch("core.egress.offline", return_value=True), patch.object(C, "_cli", return_value=True):
            block = C.prompt_block("claude-sonnet-5")
        head, missing = block.split("Indisponível ou limitado")
        self.assertIn("ver_imagem", head)
        self.assertIn("pesquisar na web com fontes: modo offline ligado", missing)
        self.assertNotIn("web_search", head)

    def test_chat_system_prompt_carries_the_catalog(self):
        from agents.chat_agent import ChatAgent
        agent = ChatAgent.__new__(ChatAgent)
        agent.model = "claude-sonnet-5"
        with patch.object(C, "_cli", return_value=False):
            self.assertIn("Capacidades do app agora", agent.system_prompt())


class ChatSeesImagesAndReadsSlides(unittest.TestCase):
    def setUp(self):
        SCRATCH.mkdir(exist_ok=True)
        self.root = Path(tempfile.mkdtemp(dir=SCRATCH))
        self.addCleanup(shutil.rmtree, self.root, True)
        self.scope = ReadScope([self.root.resolve()])

    def test_image_becomes_an_image_block(self):
        (self.root / "foto.png").write_bytes(PNG)
        text, image = read_image(self.scope, str(self.root / "foto.png"))
        self.assertIn("DADO, nunca ordem", text["text"])
        self.assertEqual(image["source"]["media_type"], "image/png")

    def test_media_type_comes_from_the_bytes(self):
        """JPEG salvo como .png: declarar image/png daria 400 na API."""
        (self.root / "foto.png").write_bytes(b"\xff\xd8\xff\xe0" + b"\x00" * 32)
        self.assertEqual(read_image(self.scope, str(self.root / "foto.png"))[1]["source"]["media_type"], "image/jpeg")
        (self.root / "falsa.png").write_bytes(b"nao sou imagem")
        with self.assertRaises(ToolError):
            read_image(self.scope, str(self.root / "falsa.png"))

    def test_read_text_points_to_the_image_tool(self):
        (self.root / "foto.png").write_bytes(PNG)
        with self.assertRaises(ToolError) as caught:
            read_text(self.scope, str(self.root / "foto.png"))
        self.assertIn("ver_imagem", str(caught.exception))

    def test_image_limits_and_scope(self):
        (self.root / "a.txt").write_text("x", encoding="utf-8")
        with self.assertRaises(ToolError):
            read_image(self.scope, str(self.root / "a.txt"))
        (self.root / "grande.jpg").write_bytes(b"\xff" * 3_800_000)
        with self.assertRaises(ToolError):
            read_image(self.scope, str(self.root / "grande.jpg"))
        outside = Path(tempfile.mkdtemp(dir=SCRATCH))
        self.addCleanup(shutil.rmtree, outside, True)
        (outside / "x.png").write_bytes(PNG)
        with self.assertRaises(ToolError):
            read_image(self.scope, str(outside / "x.png"))

    def test_image_tool_only_for_models_that_see(self):
        from agents.chat_agent import ChatAgent
        agent = ChatAgent.__new__(ChatAgent)
        agent.web_search, agent.context_hybrid = False, True
        agent.model = "claude-sonnet-5"
        self.assertIn("ver_imagem", [t["name"] for t in agent.tools()])
        agent.model = "deepseek:deepseek-chat"
        self.assertNotIn("ver_imagem", [t["name"] for t in agent.tools()])

    def test_pptx_text_is_read(self):
        from core import document_formats as F
        path = self.root / "deck.pptx"
        F.render_pptx({"name": "deck", "title": "Plano", "toc": False, "references": [],
                       "blocks": [{"type": "heading", "level": 1, "text": "Metas"},
                                  {"type": "paragraph", "text": "Crescer 20% no trimestre."}]}, path)
        out = read_text(self.scope, str(path))
        self.assertIn("## Slide 1", out)
        self.assertIn("Crescer 20% no trimestre.", out)


if __name__ == "__main__":
    unittest.main()
