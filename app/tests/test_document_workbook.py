import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from core.document_workbook import execute
from core.run_context import RunContext
from core.task_ledger import TaskLedger, LedgerUnavailable


class DocumentWorkbookTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.doc = self.root / "nota.txt"
        self.doc.write_text("dois termos\nmais um", encoding="utf-8")
        self.ledger = TaskLedger(self.root / "ledger")
        self.enterContext(patch("core.artifact_builder._default_root", return_value=self.root))

    def work(self, **kw):
        return execute(RunContext("criar planilha", lambda: False), TaskLedger(self.ledger.root),
                       str(self.doc), session="teste", **kw)

    def interrupt(self):
        token = []
        with patch("core.task_schedule.TaskSchedule.finish", side_effect=InterruptedError), self.assertRaises(InterruptedError):
            self.work(notify=token.append)
        return token[0]

    def test_resume_preserves_extraction_and_verifies_goal(self):
        token = self.interrupt()
        with patch("core.automation_files.FileActions._read_file", side_effect=AssertionError):
            result = self.work(resume=token)
        self.assertEqual(result["evidence_level"], 4)
        from openpyxl import load_workbook
        workbook = load_workbook(result["artifacts"]["files"][0], read_only=True)
        try:
            self.assertEqual(list(workbook.active.values), [("Linhas", "Palavras"), (2, 4)])
        finally:
            workbook.close()
        with patch("core.document_workbook.build_workbook", side_effect=AssertionError):
            restored = self.work(resume=token)
        self.assertEqual(restored["artifacts"], result["artifacts"])
        self.assertEqual(sum(event["type"] == "document_completed" for event in self.ledger.events(token)), 1)

    def test_modified_input_blocks_resume(self):
        token = self.interrupt()
        self.doc.write_text("mudou", encoding="utf-8")
        with self.assertRaises(LedgerUnavailable):
            self.work(resume=token)
        self.assertFalse(list(self.root.rglob("*.xlsx")))

    def test_completed_checkpoint_still_rejects_changed_artifact(self):
        result = self.work()
        target = Path(result["artifacts"]["files"][0])
        target.write_bytes(b"alterado depois da conclusao")
        with patch("core.document_workbook.build_workbook") as builder:
            with self.assertRaisesRegex(LedgerUnavailable, "incerta"):
                self.work(resume=result["task_id"])
        builder.assert_not_called()
        self.assertEqual(target.read_bytes(), b"alterado depois da conclusao")

    def test_restarting_does_not_reset_child_reservations(self):
        token = []
        with patch("core.automation_files.FileActions._read_file", side_effect=InterruptedError) as reader:
            with self.assertRaises(InterruptedError):
                self.work(notify=token.append)
            with self.assertRaises(InterruptedError):
                self.work(resume=token[0])
            with self.assertRaisesRegex(LedgerUnavailable, "Orçamento"):
                self.work(resume=token[0])
            self.assertEqual(reader.call_count, 2)

    def test_resume_cannot_enlarge_parent_action_limit(self):
        token = []
        with self.assertRaisesRegex(LedgerUnavailable, "Orçamento"):
            execute(RunContext("contar", lambda: False, max_actions=1), self.ledger,
                    str(self.doc), session="teste", notify=token.append)
        with self.assertRaisesRegex(LedgerUnavailable, "Orçamento"):
            self.work(resume=token[0])
        self.assertFalse(list(self.root.rglob("*.xlsx")))

    def interrupt_publication(self, *, link_was_created):
        import os
        token = []
        link = os.link
        def crash(src, dst):
            if link_was_created:
                link(src, dst)
            raise InterruptedError
        with patch("core.document_workbook.os.link", side_effect=crash), self.assertRaises(LedgerUnavailable):
            self.work(notify=token.append)
        return token[0]

    def test_lost_result_reconciles_exact_artifact_without_republishing(self):
        token = self.interrupt_publication(link_was_created=True)
        with patch("core.document_workbook.build_workbook", side_effect=AssertionError):
            result = self.work(resume=token)
        self.assertEqual(result["evidence_level"], 4)
        self.assertTrue(Path(result["artifacts"]["files"][0]).is_file())
        self.assertTrue(self.ledger.events(token)[-1]["reconciled"])
        self.assertEqual(len(list(self.root.glob("ResumoDocumento-*/ResumoDocumento.xlsx"))), 1)

    def test_intent_without_observed_artifact_never_republishes(self):
        token = self.interrupt_publication(link_was_created=False)
        with patch("core.document_workbook.build_workbook") as builder, self.assertRaisesRegex(LedgerUnavailable, "incerta"):
            self.work(resume=token)
        builder.assert_not_called()
        self.assertFalse(list(self.root.glob("ResumoDocumento-*/ResumoDocumento.xlsx")))

    def test_altered_artifact_blocks_reconciliation(self):
        token = self.interrupt_publication(link_was_created=True)
        path, = self.root.glob("ResumoDocumento-*/ResumoDocumento.xlsx")
        path.write_bytes(b"alterada")
        with self.assertRaisesRegex(LedgerUnavailable, "incerta"):
            self.work(resume=token)
        self.assertEqual(path.read_bytes(), b"alterada")

    def test_cli_uses_real_workbook(self):
        from scripts.document_workbook import main
        with patch("scripts.document_workbook.get_ledger", return_value=self.ledger):
            self.assertEqual(main([str(self.doc)]), 0)
        self.assertEqual(len(list(self.root.rglob("*.xlsx"))), 1)
