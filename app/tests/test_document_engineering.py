"""Artifact Engineering (Entrega A): manifesto declarativo v2, PDF profissional, DOCX e verificação em camadas.

Documentos reais em pastas temporárias; nenhuma chamada a modelo (o planejador usa transporte simulado). Cada teste
confere o ARQUIVO final com um parser separado do renderizador, não só o retorno do builder.
"""
import hashlib
import json
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import Mock

from core.document_artifact import build_document, requested_format, resolve_artifact, validate_document, verify_file
from core.document_model import normalize, read_docx, texts, verify_docx

RICH = {
    "name": "auditoria_fixture", "title": "Auditoria do repositório de teste", "subtitle": "Arquitetura e riscos",
    "author": "Creative AIx", "header": "Relatório técnico", "footer": "Fixture sintética", "toc": True,
    "blocks": [
        {"type": "heading", "level": 1, "text": "Visão geral"},
        {"type": "paragraph", "text": "O módulo maestro.py coordena dois agentes [1]."},
        {"type": "list", "ordered": True, "items": ["Ler fontes", "Analisar módulos", "Entregar o documento"]},
        {"type": "heading", "level": 2, "text": "Métricas"},
        {"type": "table", "header": ["Arquivo", "Linhas"], "rows": [["maestro.py", 120], ["agente.py", "48"]],
         "caption": "Tabela 1 — tamanho dos módulos"},
        {"type": "chart", "title": "Figura 1 — linhas por módulo", "labels": ["maestro.py", "agente.py"],
         "values": [120, 48], "unit": "linhas"},
        {"type": "quote", "text": "Toda ação passa pela política em código."},
        {"type": "note", "text": "Limitação: o programa não foi executado."},
        {"type": "page_break"},
        {"type": "heading", "level": 1, "text": "Conclusão"},
        {"type": "paragraph", "text": "Riscos sustentados pelo código estão listados acima."},
    ],
    "references": ["maestro.py:1 — classe Maestro"],
}


class Manifest(unittest.TestCase):
    def test_v1_still_accepted_and_converted(self):
        doc = normalize({"name": "a", "title": "T", "paragraphs": ["um", "dois"]})
        self.assertEqual([b["type"] for b in doc["blocks"]], ["paragraph", "paragraph"])
        self.assertEqual(texts(doc), ["T", "um", "dois"])

    def test_invalid_manifests_are_refused_with_reason(self):
        bad = [
            ({**RICH, "script": "x"}, "desconhecidos"),
            ({**RICH, "blocks": [{"type": "html", "text": "<b>x</b>"}]}, "tipo"),
            ({**RICH, "blocks": [{"type": "paragraph", "text": "Resultado: [PREENCHER]"}]}, "incompleto"),
            ({**RICH, "blocks": [{"type": "paragraph", "text": "Olá {{nome}}"}]}, "incompleto"),
            ({**RICH, "blocks": [{"type": "table", "header": ["a", "b"], "rows": [["1"]]}]}, "colunas"),
            ({**RICH, "blocks": [{"type": "chart", "title": "x", "labels": ["a"], "values": ["10"]}]}, "numérico"),
            ({**RICH, "blocks": [{"type": "chart", "title": "x", "labels": ["a"], "values": [float("nan")]}]}, "numérico"),
            ({**RICH, "blocks": [{"type": "heading", "level": 7, "text": "x"}]}, "Nível"),
            ({**RICH, "blocks": [{"type": "heading", "level": 1, "text": "só título"}]}, "além de títulos"),
            ({**RICH, "name": "../fora"}, ""),
        ]
        for manifest, word in bad:
            with self.subTest(word=word), self.assertRaises(ValueError) as ctx:
                normalize(manifest)
            self.assertIn(word, str(ctx.exception))

    def test_format_recognition(self):
        self.assertEqual(requested_format("Gere um documento Word com o resumo"), "docx")
        self.assertEqual(requested_format("Crie um DOCX com a análise"), "docx")
        self.assertEqual(requested_format("Crie um PDF e um DOCX com a análise"), "pdf+docx")  # G7: um arquivo por formato
        self.assertEqual(requested_format("Quantas palavras tem esse texto? word count"), "")


class Rendering(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name).resolve()

    def test_rich_pdf_and_docx_keep_every_text_and_are_restorable(self):
        for fmt in ("pdf", "docx"):
            with self.subTest(fmt=fmt):
                result = build_document(RICH, session="s", run="r", root=self.root, fmt=fmt)
                record, = result["artifacts"]["documents"]
                path = resolve_artifact(record["artifact_id"], "s", root=self.root)
                self.assertEqual(path.suffix, "." + fmt)
                self.assertTrue(record["mime"].endswith("pdf" if fmt == "pdf" else "wordprocessingml.document"))
                self.assertEqual(result["document"]["texts_checked"], len(texts(normalize(RICH))))
                self.assertTrue(verify_file(path))
        pdf = build_document(RICH, session="s", run="r2", root=self.root, fmt="pdf")
        self.assertGreaterEqual(pdf["document"]["pages"], 2)                      # quebra de página respeitada

    def test_model_text_is_never_markup(self):
        hostile = {"name": "seguro", "title": "<script>alert(1)</script>",
                   "blocks": [{"type": "paragraph", "text": "<img src=x onerror=alert(1)> & </w:t><w:t>"}]}
        for fmt in ("pdf", "docx"):
            result = build_document(hostile, session="s", run="h" + fmt, root=self.root, fmt=fmt)
            path = Path(result["artifacts"]["files"][0])
            if fmt == "docx":
                body = read_docx(path)
                self.assertIn("</w:t><w:t>", body)                               # texto literal, XML intacto
                with zipfile.ZipFile(path) as package:
                    self.assertNotIn("word/vbaProject.bin", package.namelist())
            else:
                from core.document_artifact import read_pdf
                body = read_pdf(path)
            self.assertIn("<script>alert(1)</script>", body)

    def test_docx_verifier_refuses_macro_external_link_and_disguised_files(self):
        result = build_document(RICH, session="s", run="m", root=self.root, fmt="docx")
        original = Path(result["artifacts"]["files"][0])
        with_macro = self.root / "macro.docx"
        with zipfile.ZipFile(original) as src, zipfile.ZipFile(with_macro, "w") as dst:
            for item in src.infolist():
                dst.writestr(item, src.read(item))
            dst.writestr("word/vbaProject.bin", b"\x00macro")
        self.assertFalse(verify_docx(with_macro))
        linked = self.root / "link.docx"
        with zipfile.ZipFile(original) as src, zipfile.ZipFile(linked, "w") as dst:
            for item in src.infolist():
                data = src.read(item)
                if item.filename == "word/_rels/document.xml.rels":
                    data = data.replace(b"</Relationships>", b'<Relationship Id="x" Type="t" Target="http://a" '
                                                             b'TargetMode="External"/></Relationships>')
                dst.writestr(item, data)
        self.assertFalse(verify_docx(linked))
        markdown = self.root / "falso.docx"
        markdown.write_text("# Relatório\n", encoding="utf-8")
        self.assertFalse(verify_docx(markdown))
        self.assertFalse(verify_file(markdown))

    def test_cancel_before_creation_leaves_no_artifact(self):
        with self.assertRaises(ValueError):
            build_document(RICH, session="s", run="c", root=self.root, fmt="docx", should_stop=lambda: True)
        self.assertFalse(list((self.root / "s").rglob("*.docx")) if (self.root / "s").exists() else [])

    def test_unsupported_format_is_refused(self):
        with self.assertRaises(ValueError):
            build_document(RICH, session="s", run="x", root=self.root, fmt="html")


class LayeredVerification(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name).resolve()

    def test_layers_separate_format_integrity_fidelity_and_truth(self):
        from core.verification import independent_check
        for fmt in ("pdf", "docx"):
            result = build_document(RICH, session="s", run="v" + fmt, root=self.root, fmt=fmt)
            params = {"manifest": RICH, "format": fmt}
            check = independent_check("create_document", params, result)
            self.assertTrue(check["ok"], check)
            self.assertEqual(check["layers"]["truthfulness"], "não verificada")       # PDF válido ≠ análise verdadeira
            self.assertEqual(check["layers"]["goal_complete"], "não verificado")
            # adulteração depois da publicação: integridade cai, mesmo com formato válido
            path = Path(result["artifacts"]["files"][0])
            other = build_document({**RICH, "title": "Outro título"}, session="s", run="o" + fmt, root=self.root, fmt=fmt)
            path.write_bytes(Path(other["artifacts"]["files"][0]).read_bytes())
            tampered = independent_check("create_document", params, result)
            self.assertFalse(tampered["ok"])
            self.assertFalse(tampered["layers"]["integrity"])
            self.assertTrue(tampered["layers"]["format"])

    def test_goal_requires_the_requested_document_format(self):
        from core.goal import Goal
        goal = Goal.parse("Gere um documento Word com o resumo do projeto")
        self.assertEqual(goal.expected, "docx")
        pdf_step = [{"action": "create_document", "params": {"format": "pdf"}}]
        docx_step = [{"action": "create_document", "params": {"format": "docx"}}]
        markdown = [{"action": "create_project", "params": {}}]
        self.assertTrue(goal.step_coverage_error("CODE", pdf_step))
        self.assertTrue(goal.step_coverage_error("CODE", markdown))
        self.assertEqual(goal.step_coverage_error("CODE", docx_step), "")

    def test_policy_refuses_unknown_document_format(self):
        from core.action_policy import authorize
        self.assertTrue(authorize("CODE", "gere um html", "create_document", {"format": "html"}))
        self.assertFalse(authorize("CODE", "gere um docx", "create_document", {"format": "docx"}))


class PlannerRoutesDocx(unittest.TestCase):
    def test_docx_request_becomes_create_document_with_format(self):
        from agents.artifact_planner import plan_artifact
        client = Mock(metrics={})
        client.message.return_value = json.dumps(RICH)
        agent = Mock(name="agent", model="m", effort="low", _client=client)
        agent.name = "DATA"
        agent._extract_task_text = lambda task: task if isinstance(task, str) else task.get("task", "")
        plan = plan_artifact(agent, "Gere um documento Word com a auditoria", {"fontes": "fixture"}, lab={
            "instructions": "", "max_tokens": 4000})
        step, = plan["steps"]
        self.assertEqual((step["action"], step["params"]["format"]), ("create_document", "docx"))
        schema = client.message.call_args.kwargs["json_schema"]
        self.assertIn("blocks", schema["properties"])

    def test_artifact_qa_reads_docx_without_external_parser(self):
        from core.artifact_qa import READABLE, read_file
        self.assertIn(".docx", READABLE)
        with tempfile.TemporaryDirectory() as tmp:
            result = build_document(RICH, session="s", run="q", root=Path(tmp), fmt="docx")
            body = read_file(result["artifacts"]["files"][0])
        self.assertIn("Riscos sustentados pelo código", body)
        self.assertIn("maestro.py", body)


if __name__ == "__main__":
    unittest.main()
