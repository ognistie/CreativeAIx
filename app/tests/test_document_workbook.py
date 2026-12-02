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
        with self.assertRaises(LedgerUnavailable):
            self.work(resume=token)

    def test_modified_input_blocks_resume(self):
        token = self.interrupt()
        self.doc.write_text("mudou", encoding="utf-8")
        with self.assertRaises(LedgerUnavailable):
            self.work(resume=token)
        self.assertFalse(list(self.root.rglob("*.xlsx")))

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

    def test_lost_result_never_republishes(self):
        token = []
        from core.artifact_builder import build_workbook
        def crash(manifest):
            build_workbook(manifest)
            raise InterruptedError
        with patch("core.document_workbook.build_workbook", side_effect=crash), self.assertRaises(LedgerUnavailable):
            self.work(notify=token.append)
        with self.assertRaises(LedgerUnavailable):
            self.work(resume=token[0])
        self.assertEqual(len(list(self.root.rglob("*.xlsx"))), 1)

    def test_cli_uses_real_workbook(self):
        from scripts.document_workbook import main
        with patch("scripts.document_workbook.get_ledger", return_value=self.ledger):
            self.assertEqual(main([str(self.doc)]), 0)
        self.assertEqual(len(list(self.root.rglob("*.xlsx"))), 1)
