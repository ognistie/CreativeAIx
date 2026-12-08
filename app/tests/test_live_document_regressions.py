"""Regressões achadas na geração REAL de documento (08/12/2026, claude-sonnet-5, 1 tentativa, US$ 0,016).

A chamada com o schema novo passou (o 400 "Schema is too complex" sumiu), mas o caminho real mostrou mais dois
defeitos que os testes com manifesto escrito à mão não pegavam:
1. o cabeçalho "Boas Praticas de Backup" é prefixo do título; a conferência do PDF cortava o cabeçalho como prefixo
   e o título sumia, então um PDF correto era recusado ("PDF sem comprovação de conteúdo");
2. "em PDF e Word" gerava só o PDF.
O manifesto em fixtures/live_document_backup.json é a saída real do modelo (conteúdo genérico, sem dado pessoal).
"""
import json
import tempfile
import unittest
from pathlib import Path

from core.document_artifact import build_document, requested_format, strip_furniture

FIXTURE = Path(__file__).parent / "fixtures" / "live_document_backup.json"


class RealManifestBuilds(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.manifest = json.loads(FIXTURE.read_text(encoding="utf-8"))

    def test_header_that_prefixes_the_title_does_not_reject_the_pdf(self):
        self.assertTrue(self.manifest["title"].startswith(self.manifest["header"]))
        result = build_document(self.manifest, session="s", run="r", root=self.root, fmt="pdf")
        self.assertEqual(result["document"]["visual_qa"]["blank_pages"], [])
        self.assertGreaterEqual(result["document"]["texts_checked"], 30)

    def test_same_manifest_as_docx(self):
        result = build_document(self.manifest, session="s", run="r", root=self.root, fmt="docx")
        self.assertIn("DOCX criado", result["result"])

    def test_real_manifest_matches_the_schema_shape(self):
        from agents.artifact_planner import DOCUMENT_SCHEMA
        self.assertEqual(set(self.manifest), set(DOCUMENT_SCHEMA["properties"]))


class FurnitureIsRemovedOnlyAsWholeLines(unittest.TestCase):
    def test_header_prefix_of_content_is_kept(self):
        page = "Boas Praticas de Backup para PMEs\r\nTexto.\r\nBoas Praticas de Backup\r\nUso interno Página 1 de 2"
        self.assertEqual(strip_furniture(page, "Boas Praticas de Backup", "Uso interno"),
                         "Boas Praticas de Backup para PMEs\r\nTexto.")

    def test_header_on_its_own_first_line_is_removed(self):
        self.assertEqual(strip_furniture("Cabeçalho\nCorpo\nPágina 2 de 3", "Cabeçalho", ""), "Corpo")

    def test_content_equal_to_footer_in_the_middle_stays(self):
        page = "Uso interno\nUso interno é a regra.\nUso interno Página 1 de 1"
        self.assertEqual(strip_furniture(page, "", "Uso interno"), "Uso interno\nUso interno é a regra.")

    def test_without_furniture_only_page_number_goes(self):
        self.assertEqual(strip_furniture("Corpo\nPagina 3 de 9", "", ""), "Corpo")


class BothFormatsAreRequested(unittest.TestCase):
    def test_pdf_and_word_in_the_order_written(self):
        cases = {"Crie um documento em PDF e Word com boas práticas": "pdf+docx",
                 "gere o relatório em Word e PDF": "docx+pdf",
                 "crie um relatório PDF/Word": "pdf+docx",
                 "crie um relatório PDF ou Word": "pdf+docx",
                 "crie um relatório em PDF": "pdf",
                 "crie um relatório no Word": "docx"}
        for task, expected in cases.items():
            with self.subTest(task):
                self.assertEqual(requested_format(task), expected)


if __name__ == "__main__":
    unittest.main()
