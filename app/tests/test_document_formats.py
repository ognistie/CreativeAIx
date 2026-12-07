"""G7: PPTX, Markdown, CSV e JSON com verificador independente; pedidos multi-formato; destino sem aspas;
reconciliação de entrega após queda; pré-visualização local; limpeza só do que nunca foi publicado."""
import csv
import json
import os
from pathlib import Path
import sys
import tempfile
import time
import unittest
import zipfile
from types import SimpleNamespace
from unittest.mock import patch
from xml.etree import ElementTree as ET

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core import document_formats as F  # noqa: E402
from core.document_artifact import (build_document, cleanup, formats_of, is_document, preview,  # noqa: E402
                                    requested_format, resolve_artifact, storage_usage)
from core.document_model import normalize  # noqa: E402

MANIFEST = {
    "name": "relatorio_vendas", "title": "Relatório de vendas", "subtitle": "Primeiro trimestre",
    "author": "Equipe sintética",
    "blocks": [
        {"type": "heading", "level": 1, "text": "Resumo"},
        {"type": "paragraph", "text": "As vendas cresceram 12% com # e * no texto [entre colchetes]."},
        {"type": "list", "items": ["Norte subiu", "Sul caiu"], "ordered": True},
        {"type": "quote", "text": "Linha um da citação\nLinha dois da citação"},
        {"type": "heading", "level": 2, "text": "Números"},
        {"type": "table", "caption": "Por região", "header": ["Região", "Total"],
         "rows": [["Norte", "1.200"], ["Sul", "=SOMA(A1:A9)"], ["Leste", "-3"]]},
        {"type": "chart", "title": "Total por região", "labels": ["Norte", "Sul"], "values": [1200, 800.5],
         "unit": "R$"},
        {"type": "code", "text": "print('ok')\n# comentário"},
        {"type": "note", "text": "Dados sintéticos de teste."},
    ],
    "references": ["Base interna sintética"],
}


class FormatDetectionTests(unittest.TestCase):
    def test_new_and_multi_formats(self):
        cases = {
            "Gere uma apresentação de slides sobre o projeto": "pptx",
            "Faça um PowerPoint com o resumo": "pptx",
            "Crie o relatório em markdown": "md",
            "Gere o relatório de vendas em CSV": "csv",
            "Gere o documento também em JSON": "json",
            "Crie um relatório em PDF e em Word": "pdf+docx",
            "Gere o relatório em pptx e pdf": "pptx+pdf",
            # negativos: código, README e combinação com planilha
            "crie um JSON de configuração": "",
            "crie um projeto python com README.md": "",
            "gere um site com slides de fotos": "",
            "crie uma planilha xlsx e um pdf": "",
            "como funciona um pdf?": "",
        }
        for task, expected in cases.items():
            with self.subTest(task=task):
                self.assertEqual(requested_format(task), expected)
        self.assertEqual(formats_of("pdf+docx"), ["pdf", "docx"])
        self.assertTrue(is_document("pptx+md"))
        self.assertFalse(is_document("xlsx"))

    def test_goal_requires_every_requested_format(self):
        from core.goal import Goal
        goal = Goal.parse("Crie um relatório em PDF e em Word sobre vendas")
        self.assertEqual(goal.expected, "pdf+docx")
        only_pdf = [{"action": "create_document", "params": {"format": "pdf"}}]
        both = only_pdf + [{"action": "create_document", "params": {"format": "docx"}}]
        self.assertIn("DOCX", goal.step_coverage_error("CODE", only_pdf))
        self.assertEqual(goal.step_coverage_error("CODE", both), "")

    def test_policy_accepts_supported_formats_only(self):
        from core.action_policy import authorize
        task = "Gere uma apresentação de slides"
        self.assertIsNone(authorize("CODE", task, "create_document", {"format": "pptx"}) or None)
        self.assertIn("não suportado", authorize("CODE", task, "create_document", {"format": "exe"}))


class RenderVerifyTests(unittest.TestCase):
    def setUp(self):
        self.doc = normalize(MANIFEST)
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)

    def render(self, fmt):
        path = self.dir / f"doc.{fmt}"
        F.render(fmt, self.doc, path)
        return path

    def test_every_format_round_trips_through_its_own_reader(self):
        for fmt in F.FORMATS:
            with self.subTest(fmt=fmt):
                path = self.render(fmt)
                self.assertTrue(F.verify(path, fmt))
                self.assertTrue(F.verify(path, fmt, self.doc))
                other = normalize({**MANIFEST, "title": "Outro título", "blocks": [
                    {"type": "table", "header": ["Região", "Total"], "rows": [["Oeste", "9"]]}]})
                self.assertFalse(F.verify(path, fmt, other))

    def test_tampered_files_fail_verification(self):
        for fmt in F.FORMATS:
            with self.subTest(fmt=fmt):
                path = self.render(fmt)
                if fmt == "pptx":                                  # zip comprimido: troca dentro do slide
                    with zipfile.ZipFile(path) as package:
                        parts = {n: package.read(n) for n in package.namelist()}
                    parts["ppt/slides/slide3.xml"] = parts["ppt/slides/slide3.xml"].replace("Norte".encode(), b"Oeste")
                    path.unlink()
                    with zipfile.ZipFile(path, "x") as package:
                        for name, data in parts.items():
                            package.writestr(name, data)
                else:
                    path.write_bytes(path.read_bytes().replace("Norte".encode(), b"Oeste"))
                self.assertFalse(F.verify(path, fmt, self.doc))

    def test_csv_neutralizes_formulas_and_needs_a_table(self):
        path = self.render("csv")
        with path.open(encoding="utf-8-sig", newline="") as stream:
            rows = list(csv.reader(stream, delimiter=";"))
        self.assertEqual(rows[2], ["Sul", "'=SOMA(A1:A9)"])
        self.assertEqual(rows[3], ["Leste", "'-3"])
        no_table = normalize({"name": "x", "title": "T", "blocks": [{"type": "paragraph", "text": "sem tabela"}]})
        with self.assertRaisesRegex(ValueError, "tabela"):
            F.render("csv", no_table, self.dir / "x.csv")

    def test_pptx_is_a_wellformed_package_with_split_sections(self):
        long = normalize({"name": "longo", "title": "Longo", "blocks": [
            {"type": "heading", "level": 1, "text": "Itens"},
            {"type": "list", "items": [f"item {i}" for i in range(30)]}]})
        path = self.dir / "longo.pptx"
        count = F.render_pptx(long, path)
        self.assertEqual(count, 1 + 3)                                   # capa + 30 itens em 3 slides
        with zipfile.ZipFile(path) as package:
            self.assertIsNone(package.testzip())
            for name in package.namelist():
                if name.endswith((".xml", ".rels")):
                    ET.fromstring(package.read(name))                    # todo XML bem formado
            self.assertIn("ppt/theme/theme1.xml", package.namelist())
        slides = F.read_pptx(path)
        self.assertEqual(slides[1].splitlines()[0], "Itens (1/3)")
        self.assertIn("item 29", slides[3])

    def test_json_is_the_canonical_manifest(self):
        data = json.loads(self.render("json").read_text(encoding="utf-8"))
        self.assertEqual(data["documento"], json.loads(json.dumps(self.doc)))

    def test_markdown_escapes_markup_and_keeps_text(self):
        text = self.render("md").read_text(encoding="utf-8")
        self.assertIn(r"\# e \* no texto \[entre colchetes\]", text)
        self.assertIn("> Linha dois da citação", text)


class ManagedStoreTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def build(self, fmt):
        return build_document(MANIFEST, session="s1", run="r1", root=self.root, fmt=fmt)

    def test_new_formats_publish_with_receipt_and_preview(self):
        for fmt in ("pptx", "md", "csv", "json"):
            with self.subTest(fmt=fmt):
                result = self.build(fmt)
                record = result["artifacts"]["documents"][0]
                self.assertEqual(resolve_artifact(record["artifact_id"], "s1", root=self.root).suffix, "." + fmt)
                shown = preview(record["artifact_id"], "s1", root=self.root)
                self.assertEqual(shown["kind"], "text")
                self.assertIn("Norte", shown["text"])
        self.assertEqual(storage_usage(self.root)[0], 4)

    def test_pdf_preview_is_a_png_of_the_first_page(self):
        record = self.build("pdf")["artifacts"]["documents"][0]
        shown = preview(record["artifact_id"], "s1", root=self.root, width=300)
        import base64
        self.assertEqual(shown["kind"], "image")
        self.assertTrue(base64.b64decode(shown["data"]).startswith(b"\x89PNG"))
        self.assertGreaterEqual(shown["pages"], 1)

    def test_preview_refuses_other_conversation(self):
        record = self.build("md")["artifacts"]["documents"][0]
        with self.assertRaises(ValueError):
            preview(record["artifact_id"], "outra", root=self.root)

    def test_cleanup_removes_only_unpublished_leftovers(self):
        record = self.build("md")["artifacts"]["documents"][0]
        run = self.root / "s1" / "r1"
        old_stage, new_stage = run / ".staging-velho", run / ".staging-novo"
        broken = run / ("b" * 32)
        for folder in (old_stage, new_stage, broken):
            folder.mkdir()
        past = time.time() - 7200
        os.utime(old_stage, (past, past))
        os.utime(broken, (past, past))
        removed = cleanup(self.root)
        self.assertEqual(removed, {"staging": 1, "incomplete": 1, "expired": 0})
        self.assertTrue(new_stage.exists())
        resolve_artifact(record["artifact_id"], "s1", root=self.root)       # publicado continua
        published = run / record["artifact_id"]
        os.utime(published, (past - 86400 * 40, past - 86400 * 40))
        self.assertEqual(cleanup(self.root)["expired"], 0)                    # sem retenção: nunca apaga
        self.assertEqual(cleanup(self.root, retention_days=30)["expired"], 1)


class VisualQaTests(unittest.TestCase):
    def test_blank_page_and_edge_ink_are_detected(self):
        from core.document_artifact import _application, visual_qa
        from PySide6.QtCore import QPointF
        from PySide6.QtGui import QFont, QPainter, QPdfWriter
        _application()
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "qa.pdf"
            writer = QPdfWriter(str(path))
            painter = QPainter(writer)
            painter.setFont(QFont("Arial", 12))
            painter.drawText(QPointF(800, 800), "Página com texto")         # página 1: normal
            writer.newPage()                                                 # página 2: em branco
            writer.newPage()
            painter.drawText(QPointF(writer.width() - 60, 900), "CORTADO NA BORDA DIREITA")   # página 3
            painter.end()
            qa = visual_qa(path)
        self.assertEqual((qa["pages"], qa["blank_pages"], qa["edge_pages"]), (3, [2], [3]))

    def test_rendered_report_has_no_blank_or_clipped_page(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = build_document(MANIFEST, session="s1", run="r1", root=Path(tmp), fmt="pdf")
        qa = result["document"]["visual_qa"]
        self.assertEqual((qa["blank_pages"], qa["edge_pages"]), ([], []))


class DeliveryTests(unittest.TestCase):
    def setUp(self):
        internal = patch("core.artifact_export._INTERNAL", ())
        internal.start()
        self.addCleanup(internal.stop)
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name).resolve()

    def test_unquoted_destination(self):
        from core.artifact_export import requested_destination
        self.assertEqual(requested_destination(r"Gere o PDF e salve em C:\Relatorios\2026."), r"C:\Relatorios\2026")
        self.assertEqual(requested_destination(r"leia C:\dados\x.txt e grave na pasta D:\saida"), r"D:\saida")
        self.assertEqual(requested_destination(r"resuma C:\dados\x.txt"), "")

    def test_multi_format_delivery_and_crash_reconciliation(self):
        from core.artifact_export import deliver, proven
        from core.task_ledger import TaskLedger
        store, dest = self.tmp / "store", self.tmp / "destino"
        dest.mkdir()
        records = []
        for fmt in ("md", "json"):
            built = build_document(MANIFEST, session="s1", run="r1", root=store, fmt=fmt)
            records += built["artifacts"]["documents"]
        run = SimpleNamespace(contract=SimpleNamespace(destination=str(dest), expected="md+json"), exported=[])
        ledger = TaskLedger(self.tmp / "ledger")
        ledger.begin("t1", "pedido sintético")
        # queda: a intenção do MD foi gravada e o arquivo copiado, mas a nota de entrega não
        first = records[0]
        ledger.effect("t1", "export-" + first["artifact_id"], "intent", agent="CODE", action="export_artifact",
                      kind="write", session_id="s1", policy="teste")
        src = resolve_artifact(first["artifact_id"], "s1", root=store)
        from core.artifact_export import export
        export(str(src), str(dest), first, on_allocate=lambda proof: ledger._write(
            't1', {'type': 'note', 'kind': 'artifact_export_allocated', **proof}, required=True))
        proofs = deliver(run, {"documents": records}, ledger=ledger, task_id="t1", root=store)
        self.assertEqual([p["method"] for p in proofs], ["reconciled_after_crash", "exclusive_create_sha256"])
        self.assertEqual(sorted(p.name for p in dest.iterdir()), sorted(r["name"] for r in records))  # sem "(2)"
        run.exported = proofs
        self.assertTrue(proven(run))
        run.exported = proofs[:1]
        self.assertFalse(proven(run))                                        # falta o JSON
        # Repetir a entrega já confirmada reutiliza a prova; não cria cópia (2).
        repeated = deliver(run, {'documents': records}, ledger=ledger, task_id='t1', root=store)
        self.assertEqual([p['path'] for p in repeated], [p['path'] for p in proofs])
        self.assertEqual(sorted(p.name for p in dest.iterdir()), sorted(r['name'] for r in records))
        (dest / records[0]['name']).write_text('alterado', encoding='utf-8')
        from core.artifact_export import ExportRefused
        with self.assertRaises(ExportRefused):
            deliver(run, {'documents': records}, ledger=ledger, task_id='t1', root=store)


if __name__ == "__main__":
    unittest.main()


class HardContentTests(unittest.TestCase):
    """Item 11: conteúdo difícil (símbolos, acentos, texto parecido com fórmula) em todos os formatos."""

    HARD = {"name": "conteudo-dificil", "title": "Relatório – Ação ✓", "subtitle": "Versão “final” ★",
            "header": "Confidencial", "footer": "Rodapé", "blocks": [
                {"type": "paragraph", "text": "Coração, açúcar; 50% < 70% > 10%; R$ 1.234,56; A → B ≥ C ✓."},
                {"type": "list", "items": ["=SOMA(A1:A3) como texto", "-traço", "@menção", "+55 11"]},
                {"type": "table", "header": ["Região", "Valor", "Obs"],
                 "rows": [["Sul", 1200.5, ""], ["Norte", -30, "=HYPERLINK(\"http://x\")"]]}]}

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def test_symbols_survive_every_format_and_pass_the_independent_check(self):
        from core.verification import independent_check
        fonts = Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts"
        for fmt in ("pdf", "docx", "pptx", "md", "csv", "json"):
            if fmt == "pdf" and not (fonts / "seguisym.ttf").is_file():
                continue
            with self.subTest(fmt=fmt):
                result = build_document(json.loads(json.dumps(self.HARD)), session="s1", run="r-" + fmt,
                                        root=self.root, fmt=fmt)
                check = independent_check("create_document", {"manifest": self.HARD, "format": fmt}, result)
                self.assertTrue(check["ok"], check["observed"])

    def test_pdf_names_the_character_it_cannot_print(self):
        manifest = {"name": "emoji", "title": "T", "blocks": [{"type": "paragraph", "text": "Feito 😀 hoje."}]}
        with self.assertRaises(ValueError) as raised:
            build_document(manifest, session="s1", run="r1", root=self.root, fmt="pdf")
        self.assertIn("😀", str(raised.exception))
        self.assertIn("DOCX", str(raised.exception))
        self.assertEqual(storage_usage(self.root)[0], 0)

    def test_workbook_keeps_phone_like_text_as_text_never_formula(self):
        from core.artifact_builder import build_workbook
        result = build_workbook({"name": "contatos", "sheets": [{"title": "Contatos", "rows": [
            ["Nome", "Telefone", "Obs"], ["Ana", "+55 (11) 99999-0000", "-urgente"], ["Bia", "@bia", "+1"]]}]},
            root=self.root)
        self.assertTrue(result["success"])
        xml = zipfile.ZipFile(result["artifacts"]["files"][0]).read("xl/worksheets/sheet1.xml").decode()
        self.assertNotIn("<f>", xml)
        self.assertIn('<c r="B2" t="inlineStr"><is><t>+55 (11) 99999-0000</t>', xml)

    def test_workbook_still_refuses_text_that_becomes_a_formula_when_edited(self):
        from core.artifact_builder import validate_workbook
        for value in ("@SUM(A1:A2)", "+A1", "-$B$2*3", "+HYPERLINK(\"http://x\")", "-2+3+cmd|' /C calc'!A0"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                validate_workbook({"name": "x", "sheets": [{"title": "A", "rows": [["c"], [value]]}]})

    def test_instructions_in_place_of_content_are_refused_but_real_text_passes(self):
        def doc(text):
            return {"name": "x", "title": "T", "blocks": [{"type": "paragraph", "text": text}]}
        for text in ("(adicione aqui o resumo)", "[...]", "Prezado <nome do cliente>,", "Total: R$ X.XXX,XX",
                     "Valor (insira o total)"):
            with self.subTest(refused=text), self.assertRaises(ValueError):
                normalize(doc(text))
        for text in ("Ele disse que [...] não voltaria.", "Data a ser definida.", "O valor é R$ 10,00 (ver tabela 2)."):
            with self.subTest(accepted=text):
                self.assertEqual(normalize(doc(text))["blocks"][0]["text"], text)
