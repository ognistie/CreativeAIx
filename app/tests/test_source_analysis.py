"""Análise de fontes (Entrega B): mapa, módulos, relações, riscos com arquivo:linha, cobertura e fundamentação.

Repositório sintético em pasta temporária. Nada executa o código analisado; nenhum modelo é chamado. Inclui os
cenários do prompt: auditoria maior que o limite (parcial, nunca "integral"), segredo que não pode ser lido,
fonte alterada depois da análise (sem sustentação) e entrega DOCX pelo Controller.
"""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from core.source_analysis import analyze_source, grounding_errors, to_manifest

CANARY = "sk-canario-NAO-PODE-APARECER-123456"


def make_repo(root: Path) -> Path:
    repo = root / "repo"
    (repo / "app" / "agents").mkdir(parents=True)
    (repo / "ui" / "src").mkdir(parents=True)
    (repo / "node_modules" / "lib").mkdir(parents=True)
    (repo / "app" / "main.py").write_text(
        '"""Ponto de entrada do assistente."""\nfrom app.agents import maestro\n\n\ndef main():\n'
        '    return maestro.Maestro().run()\n\n\nif __name__ == "__main__":\n    main()\n', encoding="utf-8")
    (repo / "app" / "agents" / "__init__.py").write_text("", encoding="utf-8")
    (repo / "app" / "agents" / "maestro.py").write_text(
        '"""Coordena os agentes especializados."""\nimport subprocess\nfrom app.agents import worker\n\n\n'
        'class Maestro:\n    """Planeja e delega."""\n    def run(self):\n        return worker.execute("ls")\n\n'
        '    def plan(self):\n        return []\n', encoding="utf-8")
    (repo / "app" / "agents" / "worker.py").write_text(
        '"""Executa passos."""\nimport subprocess\n\n\ndef execute(cmd):\n'
        '    return subprocess.run(cmd, shell=True)  # TODO validar comando\n\n\ndef evaluate(expr):\n'
        '    return eval(expr)\n', encoding="utf-8")
    (repo / "ui" / "src" / "App.tsx").write_text(
        'import React from "react";\nexport function App() {\n  return <div dangerouslySetInnerHTML={{__html: x}} />;\n}\n',
        encoding="utf-8")
    (repo / "requirements.txt").write_text("anthropic>=0.125\nPyYAML>=6.0\n", encoding="utf-8")
    (repo / "package.json").write_text(json.dumps({"dependencies": {"react": "^18.3.1"}, "scripts": {"build": "vite build"}}),
                                       encoding="utf-8")
    (repo / "README.md").write_text("# Projeto\n## Arquitetura\n", encoding="utf-8")
    (repo / ".env").write_text(f"ANTHROPIC_API_KEY={CANARY}\n", encoding="utf-8")
    (repo / "node_modules" / "lib" / "index.js").write_text("eval('x')\n", encoding="utf-8")
    (repo / "logo.png").write_bytes(b"\x89PNG....")
    return repo


class Analysis(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name).resolve()
        self.repo = make_repo(self.root)

    def test_map_modules_relations_and_risks_are_grounded(self):
        report = analyze_source(str(self.repo))
        cov = report["coverage"]
        self.assertTrue(cov["complete"])
        self.assertEqual(cov["read"], cov["eligible"])
        self.assertIn("pasta gerada, oculta ou de estado local", cov["excluded"])       # node_modules
        self.assertIn("possível segredo (não lido)", cov["excluded"])                    # .env
        self.assertIn("formato não analisado", cov["excluded"])                          # png
        self.assertEqual(set(report["dependencies"]), {"Python", "JavaScript"})
        self.assertIn("react", report["dependencies"]["JavaScript"])
        maestro = next(m for m in report["modules"] if m["file"] == "app/agents/maestro.py")
        self.assertEqual(maestro["docstring"], "Coordena os agentes especializados.")
        self.assertEqual(maestro["classes"][0]["methods"], ["run", "plan"])
        flow, = report["flows"]
        self.assertEqual(flow["entry"], "app/main.py")
        self.assertEqual(flow["reaches"], ["app/agents/maestro.py", "app/agents/worker.py"])
        kinds = {(f["kind"], f["file"], f["line"]) for f in report["findings"]}
        self.assertIn(("processo com shell=True", "app/agents/worker.py", 6), kinds)
        self.assertIn(("execução dinâmica de código", "app/agents/worker.py", 10), kinds)
        self.assertIn(("HTML injetado sem sanitização", "ui/src/App.tsx", 3), kinds)
        self.assertFalse(any(f["file"].startswith("node_modules") for f in report["findings"]))
        self.assertEqual(grounding_errors(report, str(self.repo)), [])

    def test_secret_is_never_read_or_reported(self):
        report = analyze_source(str(self.repo))
        self.assertNotIn(CANARY, json.dumps(report, ensure_ascii=False))
        self.assertNotIn(CANARY, json.dumps(to_manifest(report), ensure_ascii=False))
        self.assertFalse(any(r["relative"] == ".env" for r in report["receipts"]))

    def test_more_files_than_the_limit_is_partial_never_integral(self):
        for i in range(8):
            (self.repo / "app" / f"extra_{i}.py").write_text(f'"""Módulo {i}."""\n', encoding="utf-8")
        report = analyze_source(str(self.repo), max_files=5)
        cov = report["coverage"]
        self.assertFalse(cov["complete"])
        self.assertEqual(cov["read"], 5)
        self.assertEqual(cov["not_read"], cov["eligible"] - 5)
        manifest = to_manifest(report)
        note = next(b for b in manifest["blocks"] if b["type"] == "note")
        self.assertIn("PARCIAL", note["text"])
        self.assertEqual(manifest["footer"], "Cobertura parcial")

    def test_changed_source_after_analysis_loses_grounding(self):
        report = analyze_source(str(self.repo))
        worker = self.repo / "app" / "agents" / "worker.py"
        worker.write_text(worker.read_text(encoding="utf-8").replace("shell=True", "shell=False"), encoding="utf-8")
        self.assertIn("app/agents/worker.py:6", grounding_errors(report, str(self.repo)))

    def test_cancel_returns_partial_coverage(self):
        calls = {"n": 0}

        def stop():
            calls["n"] += 1
            return calls["n"] > 4
        report = analyze_source(str(self.repo), should_stop=stop)
        self.assertEqual(report["coverage"]["stopped"], "cancelada")
        self.assertFalse(report["coverage"]["complete"])

    def test_analysis_never_writes_to_the_source(self):
        before = {p: p.read_bytes() for p in self.repo.rglob("*") if p.is_file()}
        analyze_source(str(self.repo))
        after = {p: p.read_bytes() for p in self.repo.rglob("*") if p.is_file()}
        self.assertEqual(before, after)


class FalseFindingsAndFocus(unittest.TestCase):
    """Achados falsos (padrão dentro de string/comentário), natureza, identidade, foco e cobertura de termos."""

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.repo = Path(temporary.name).resolve() / "repo"
        (self.repo / "billing").mkdir(parents=True)
        (self.repo / "admin").mkdir()
        (self.repo / "admin" / "docs.py").write_text(
            '"""Nunca use eval( nem os.system( aqui; verify=False é proibido."""\n'
            'AVISO = "pickle.loads( é perigoso"  # comentário com eval(x)\n'
            'texto = "# TODO isto é string, não pendência"\n'
            'def ok():\n    return 1  # TODO revisar de verdade\n', encoding="utf-8")
        (self.repo / "billing" / "invoice.py").write_text(
            '"""Faturas."""\nclass InvoiceBuilder:\n    def total(self):\n        return eval("1+1")\n',
            encoding="utf-8")
        (self.repo / "admin" / "broken.py").write_text("def x(:\n    pass\n", encoding="utf-8")

    def test_patterns_inside_strings_and_comments_are_not_findings(self):
        report = analyze_source(str(self.repo))
        found = {(f["file"], f["line"], f["kind"]) for f in report["findings"]}
        self.assertIn(("billing/invoice.py", 4, "execução dinâmica de código"), found)
        self.assertIn(("admin/docs.py", 5, "pendência registrada no código (TODO/FIXME)"), found)
        self.assertFalse([f for f in found if f[0] == "admin/docs.py" and f[1] in (1, 2, 3)], found)
        natures = {f["kind"]: f["nature"] for f in report["findings"]}
        self.assertEqual(natures["arquivo Python com erro de sintaxe"], "comprovado")
        self.assertEqual(natures["execução dinâmica de código"], "heurístico")
        sha = {r["relative"]: r["sha256"] for r in report["receipts"]}
        self.assertTrue(all(f["file_sha256"] == sha[f["file"]] for f in report["findings"]))
        self.assertEqual(grounding_errors(report, str(self.repo)), [])

    def test_focus_reads_matching_files_first_within_the_same_limit(self):
        from core.source_analysis import focus_terms
        focus = focus_terms('Analise o código de billing em "C:\\x" e gere o relatório')
        self.assertEqual(focus, ("billing",))
        report = analyze_source(str(self.repo), max_files=1, focus=focus)
        self.assertEqual([r["relative"] for r in report["receipts"]], ["billing/invoice.py"])
        self.assertFalse(report["coverage"]["complete"])
        plain = analyze_source(str(self.repo), max_files=1)
        self.assertNotEqual([r["relative"] for r in plain["receipts"]], ["billing/invoice.py"])

    def test_requirements_coverage_and_hierarchy(self):
        from core.source_analysis import requirements_coverage
        report = analyze_source(str(self.repo))
        rows = {r["term"]: r for r in requirements_coverage(report, str(self.repo), ("invoice", "pagamento"))}
        self.assertEqual(rows["invoice"]["status"], "com evidência")
        self.assertIn({"file": "billing/invoice.py", "line": 2, "name": "InvoiceBuilder"}, rows["invoice"]["evidence"])
        self.assertEqual(rows["pagamento"]["status"], "sem evidência no código lido")
        folders = {r["folder"]: r for r in report["hierarchy"]}
        self.assertEqual(folders["billing"]["findings"], 1)
        report["requirements"] = list(rows.values())
        manifest = to_manifest(report)
        captions = [b.get("caption", "") for b in manifest["blocks"] if b["type"] == "table"]
        self.assertTrue(any("termos do pedido" in c for c in captions))
        self.assertTrue(any("por pasta" in c for c in captions))


class Delivery(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name).resolve()
        self.repo = make_repo(self.root)

    def test_report_in_docx_is_verified_and_partial_when_truncated(self):
        from core.source_report import build_source_report
        from core.verification import independent_check
        from core.document_model import read_docx
        with patch("core.source_analysis.MAX_FILES", 3):
            result = build_source_report(str(self.repo), session="s", run="r", root=self.root / "out", fmt="docx")
            check = independent_check("create_source_report", {"source": str(self.repo), "format": "docx"}, result)
        self.assertTrue(check["ok"], check)
        self.assertFalse(check["complete"])
        self.assertIn("parcial (3 de", check["observed"])
        body = read_docx(result["artifacts"]["files"][0])
        self.assertIn("Cobertura PARCIAL", body)
        self.assertIn("PARCIAL", result["result"])

    def test_tampered_source_fails_independent_check(self):
        from core.source_report import build_source_report
        from core.verification import independent_check
        result = build_source_report(str(self.repo), session="s", run="t", root=self.root / "out")
        (self.repo / "app" / "agents" / "worker.py").write_text('"""Executa passos."""\n', encoding="utf-8")
        check = independent_check("create_source_report", {"source": str(self.repo)}, result)
        self.assertFalse(check["ok"])

    def test_report_verification_uses_original_request_focus_and_requirements(self):
        from core.source_report import build_source_report
        from core.verification import independent_check
        request = 'Analise invoice e segurança, relatando os termos ausentes.'
        result = build_source_report(str(self.repo), session='s', run='focused', root=self.root / 'out',
                                     fmt='docx', request=request)
        params = {'source': str(self.repo), '_source_request': request}
        check = independent_check('create_source_report', params, result)
        self.assertTrue(check['ok'], check)
        self.assertFalse(check['complete'])
        wrong = independent_check('create_source_report', {**params, '_source_request': 'Audite desempenho'}, result)
        self.assertFalse(wrong['ok'])

    def test_policy_refuses_unknown_report_format(self):
        from core.action_policy import authorize
        task = f'Analise o código da pasta "{self.repo}" e gere um documento Word'
        self.assertTrue(authorize("CODE", task, "create_source_report", {"source": str(self.repo), "format": "html"}))
        self.assertFalse(authorize("CODE", task, "create_source_report", {"source": str(self.repo), "format": "docx"}))

    def test_planner_sends_docx_analysis_to_source_report(self):
        from unittest.mock import Mock
        from agents.artifact_planner import plan_artifact
        agent = Mock(model="m", effort="low", _client=Mock(metrics={}))
        agent.name = "CODE"
        agent._extract_task_text = lambda task: task
        plan = plan_artifact(agent, f'Analise o código da pasta "{self.repo}" e gere um documento Word', {})
        step, = plan["steps"]
        self.assertEqual((step["action"], step["params"]["format"]), ("create_source_report", "docx"))
        agent._client.message.assert_not_called()                         # análise local: zero chamadas de modelo


if __name__ == "__main__":
    unittest.main()
