"""Verificação independente (Phase VI.2): segunda conferência do estado final, fora do handler que executou.

Arquivos temporários; nada de desktop. Um executor que declara sucesso falso perde o "verificado" e o falso sucesso
é contado. Ações sem verificador ficam como estavam (não inventa verificação).
"""
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core.verification import apply_independent_check, independent_check


class IndependentVerification(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)

    def ok(self, **extra):
        return {"success": True, "verified": True, **extra}

    def test_folder_move_copy_and_write(self):
        folder = self.dir / "relatorios"
        self.assertFalse(independent_check("create_folder", {"path": str(folder)}, self.ok())["ok"])
        folder.mkdir()
        self.assertTrue(independent_check("create_folder", {"path": str(folder)}, self.ok())["ok"])

        src, dst = self.dir / "a.txt", self.dir / "b.txt"
        src.write_text("igual", encoding="utf-8")
        dst.write_text("diferente", encoding="utf-8")
        self.assertFalse(independent_check("copy_file", {"source": str(src), "destination": str(dst)}, self.ok())["ok"])
        dst.write_text("igual", encoding="utf-8")
        check = independent_check("copy_file", {"source": str(src), "destination": str(dst)}, self.ok())
        self.assertEqual((check["ok"], check["method"]), (True, "sha256_equal"))

        moved = self.dir / "c.txt"
        self.assertFalse(independent_check("move_file", {"source": str(src), "destination": str(moved)}, self.ok())["ok"])
        src.rename(moved)
        self.assertTrue(independent_check("move_file", {"source": str(src), "destination": str(moved)}, self.ok())["ok"])

        target = self.dir / "nota.txt"
        target.write_text("outro texto", encoding="utf-8")
        self.assertFalse(independent_check("write_file", {"path": str(target), "content": "pedido"}, self.ok())["ok"])

    def test_workbook_is_reopened(self):
        from openpyxl import Workbook
        path = self.dir / "gastos.xlsx"
        wb = Workbook()
        wb.active.title = "Resumo"
        wb.save(path)
        result = self.ok(artifacts={"files": [str(path)]})
        good = independent_check("create_workbook", {"manifest": {"sheets": [{"title": "Resumo"}]}}, result)
        bad = independent_check("create_workbook", {"manifest": {"sheets": [{"title": "Gastos"}]}}, result)
        self.assertTrue(good["ok"])
        self.assertFalse(bad["ok"])
        self.assertFalse(independent_check("create_workbook", {}, self.ok())["ok"])

    def test_false_success_loses_verified_and_unknown_actions_pass_through(self):
        folder = self.dir / "nunca-criada"
        out = apply_independent_check("create_folder", {"path": str(folder)}, self.ok())
        self.assertFalse(out["verified"])
        self.assertTrue(out["false_success"])
        self.assertEqual(out["independent_check"]["version"], "independent-v4")
        untouched = self.ok(result="cliquei")
        self.assertIs(apply_independent_check("vision_click", {}, untouched), untouched)
        unverified = {"success": True, "verified": False}
        self.assertIs(apply_independent_check("create_folder", {"path": str(folder)}, unverified), unverified)

    def test_learning_never_sees_a_false_success(self):
        from core.step_runtime import verified_success
        out = apply_independent_check("create_folder", {"path": str(self.dir / "x")}, self.ok())
        self.assertFalse(verified_success([out]))

    def test_adaptive_copy_verifies_the_dispatched_source_before_counting_recovery(self):
        from core.automation_files import FileActions
        from core.run_context import RunContext
        nested = self.dir / "nested"
        nested.mkdir()
        (nested / "status.txt").write_text("verde", encoding="utf-8")
        for tampered in (False, True):
            with self.subTest(tampered=tampered):
                target = self.dir / f"resultado-{tampered}.txt"
                params = {"source": str(self.dir / "status.txt"), "destination": str(target)}
                run = RunContext(f"Copie status.txt em {self.dir} para {target}", lambda: False)

                def dispatch(effective):
                    result = FileActions()._copy_file(effective)
                    if tampered and result.get("success"):
                        target.write_text("divergente", encoding="utf-8")
                    return result

                result = run.execute_step("FILE", "copy_file", params, dispatch,
                                          authorize_patch=lambda p: p["source"] == str(nested / "status.txt"),
                                          allow_directory=lambda p: Path(p).is_relative_to(self.dir))
                self.assertEqual(result["outcome"], "false_success" if tampered else "verified")
                self.assertEqual(result["independent_check"]["method"], "sha256_equal")
                self.assertEqual(run.runtime.recovered, 0 if tampered else 1)

    def test_workbook_correct_tabs_with_wrong_cells_cannot_teach(self):
        from openpyxl import Workbook
        from core.step_runtime import verified_success
        path = self.dir / "conteudo.xlsx"
        wb = Workbook()
        wb.active.title = "Resumo"
        wb.active["A1"] = 99
        wb.save(path)
        wb.close()
        out = apply_independent_check("create_workbook", {"manifest": {"sheets": [
            {"title": "Resumo", "rows": [[17]]}]}}, self.ok(artifacts={"files": [str(path)]}))
        self.assertTrue(out["false_success"])
        self.assertFalse(verified_success([out]))
        wb = Workbook()
        wb.active.title = "Resumo"
        wb.active["A1"] = 1
        wb.save(path)
        wb.close()
        self.assertFalse(independent_check("create_workbook", {"manifest": {"sheets": [
            {"title": "Resumo", "rows": [[True]]}]}}, self.ok(artifacts={"files": [str(path)]}))["ok"])

    def test_metrics_count_false_successes(self):
        from core.quality_metrics import compute
        m = compute([{"success": True, "duration_ms": 10, "runtime": {"false_successes": 2}}], [])
        self.assertEqual(m["falsos_sucessos"], 2)

    def test_evidence_levels_at_runtime_boundary(self):
        from core.run_context import RunContext
        from core.step_runtime import verified_success
        from core.verification import EvidenceLevel

        run = RunContext("Conferir uma pasta", lambda: False, None)
        folder = self.dir / "dados"
        folder.mkdir()
        def dispatch(action, params, result, review=lambda _, out: out):
            return run.execute_step("FILE", action, params, lambda _: result,
                                    authorize_patch=lambda _: False, allow_directory=lambda _: False,
                                    review=review)

        self.assertEqual(dispatch("list_files", {}, {"success": True})["evidence_level"], 1)
        observed = dispatch("list_files", {}, self.ok(evidence_level=4, independent_check={"ok": True}))
        self.assertEqual(observed["evidence_level"], 2)
        self.assertFalse(verified_success([observed], minimum=EvidenceLevel.INDEPENDENT))
        # Uma confirmação alegada pelo executor não é prova independente.
        self.assertFalse(verified_success([observed], minimum=EvidenceLevel.OBJECTIVE))
        self.assertEqual(dispatch("list_files", {}, {"success": False, "status": "partial"})["evidence_level"], 0)
        result = dispatch("create_folder", {"path": str(folder)}, self.ok())
        self.assertEqual(result["evidence_level"], 3)
        bad = dispatch("create_folder", {"path": str(folder / "ausente")}, self.ok(),
                       review=lambda *_: self.ok())
        self.assertTrue(bad["false_success"])
        self.assertEqual(bad["evidence_level"], 0)

    def test_project_checks_effective_content_and_does_not_open_reported_paths(self):
        from core.artifact_builder import build_project
        from core.project_versions import apply_edit
        from core.step_runtime import verified_success

        manifest = {"name": "demo", "files": [{"path": "main.py", "content": "print(1)\n"}]}
        built = build_project(manifest, root=self.dir)
        folder = Path(built["artifacts"]["folder"])
        with patch("core.artifact_builder._default_root", return_value=self.dir):
            check = independent_check("create_project", {"manifest": manifest}, built)
            self.assertTrue(check["ok"])
            (folder / "main.py").write_bytes(b"print(2)\n")
            out = apply_independent_check("create_project", {"manifest": manifest}, built)
            self.assertTrue(out["false_success"])
            self.assertFalse(verified_success([out]))

        edit = {"folder": str(folder), "files": [{"path": "main.py", "content": "print(3)\n"}]}
        self.assertTrue(apply_edit(edit["folder"], edit["files"])["ok"])
        built["artifacts"]["files"] = [str(self.dir / "irrelevante.txt")]
        self.assertTrue(independent_check("edit_project", edit, built)["ok"])
        (folder / "main.py").write_bytes(b"print(4)\n")
        self.assertFalse(independent_check("edit_project", edit, built)["ok"])


if __name__ == "__main__":
    unittest.main()
