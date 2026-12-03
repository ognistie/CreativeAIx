"""Leituras retomáveis sem repetir o despacho e sem ampliar sessão."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import unittest

from core.automation_files import FileActions
from core.goal import assess
from core.resumable_reads import execute, parse
from core.run_context import RunContext
from core.task_ledger import LedgerUnavailable, TaskLedger


class ResumableReadsTests(unittest.TestCase):
    def test_conventional_multiple_reads_use_same_durable_protocol(self):
        self.original = f'Leia integralmente "{self.first}" e "{self.second}"'
        command = self.interrupted()
        result = execute(RunContext(command, lambda: False), TaskLedger(self.ledger.root),
                         parse(command), session="sessao")
        self.assertIn("Primeiro, maior", result)
        self.assertEqual(sum(e["type"] == "graph_result" for e in self.ledger.events(self.token)), 2)

    def test_conventional_unsupported_read_preserves_existing_route(self):
        self.assertIsNone(parse(f'Leia "{self.first}"'))
        self.assertIsNone(parse(f'Leia "{self.first}" e "{self.root / "arquivo.pdf"}"'))
        self.first.write_text("x" * 5000, encoding="utf-8")
        self.assertIsNone(parse(f'Leia "{self.first}" e "{self.second}"'))

    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.ledger = TaskLedger(self.root / "ledger")
        self.first, self.second = self.root / "a.txt", self.root / "b.txt"
        self.first.write_text("Primeiro, maior", encoding="utf-8")
        self.second.write_text("2", encoding="utf-8")
        self.original = f'Leia integralmente "{self.first}" e "{self.second}" com retomada'
        self.token = None

    def interrupted(self, quota=None):
        cancelled = False
        called = []
        original = FileActions._read_file

        def read(engine, params):
            nonlocal cancelled
            called.append(Path(params["path"]).name)
            result = original(engine, params)
            cancelled = True
            return result

        run = RunContext(self.original, lambda: cancelled)
        with patch.object(FileActions, "_read_file", read), self.assertRaises(LedgerUnavailable):
            execute(run, self.ledger, parse(self.original), session="sessao",
                    notify=lambda token: setattr(self, "token", token), per_agent=quota)
        self.assertEqual(called, ["b.txt"])
        return f"/retomar-leitura {self.token} {self.original}"

    def test_resume_reuses_verified_read_and_preserves_result_order(self):
        command = self.interrupted()
        run = RunContext(command, lambda: False)
        original = FileActions._read_file
        called = []

        def read(engine, params):
            called.append(Path(params["path"]).name)
            return original(engine, params)

        with patch.object(FileActions, "_read_file", read):
            result = execute(run, TaskLedger(self.ledger.root), parse(command), session="sessao")
        self.assertEqual(called, ["a.txt"])
        self.assertTrue(assess(run, True).goal_verified)
        self.assertLess(result.index("Primeiro, maior"), result.index("Arquivo 2"))
        self.assertEqual([e["type"] for e in self.ledger.events(self.token)], [
            "graph_created", "graph_order", "graph_result", "graph_result"])

    def test_rejects_changed_scope_or_content(self):
        command = self.interrupted()
        self.second.write_text("alterado", encoding="utf-8")
        for session in ("outra", "sessao"):
            with self.subTest(session=session), patch.object(FileActions, "_read_file") as read:
                with self.assertRaises(LedgerUnavailable):
                    execute(RunContext(command, lambda: False), self.ledger, parse(command), session=session)
                read.assert_not_called()

    def test_restart_preserves_exhausted_agent_action_budget(self):
        quota = {"actions": 1}
        command = self.interrupted(quota)
        with patch.object(FileActions, "_read_file") as read, self.assertRaises(LedgerUnavailable):
            execute(RunContext(command, lambda: False), TaskLedger(self.ledger.root), parse(command),
                    session="sessao", per_agent=quota)
        read.assert_not_called()

    def test_resume_replans_only_pending_nodes_when_input_sizes_change(self):
        third = self.root / "c.txt"
        third.write_text("um terceiro arquivo maior que o primeiro", encoding="utf-8")
        self.original = f'Leia "{self.first}" e "{self.second}" e "{third}" com retomada'
        command = self.interrupted()
        third.write_text("3", encoding="utf-8")
        run = RunContext(command, lambda: False)
        original = FileActions._read_file
        calls = []

        def observe(engine, params):
            calls.append(Path(params["path"]).name)
            return original(engine, params)

        with patch.object(FileActions, "_read_file", observe):
            execute(run, self.ledger, parse(command), session="sessao")
        self.assertEqual(calls, ["c.txt", "a.txt"])
        orders = [event["order"] for event in self.ledger.events(self.token) if event["type"] == "graph_order"]
        self.assertEqual(orders, [[2, 1, 3], [2, 3, 1]])

    def test_history_preserves_interruption_marker_and_replaces_it_on_finish(self):
        from desktop import history_store
        target = self.root / "history.jsonl"
        with patch.object(history_store, "HISTORY_FILE", target):
            row = {"id": "task", "task": self.original, "read_resume_token": "read-" + "a" * 32}
            history_store.append(row, durable=True)
            self.assertEqual(history_store.list_all(), [row])
            self.assertEqual(target.read_text(encoding="utf-8"), "")
            final = {**row, "success": True}
            history_store.append(final)
            self.assertEqual(history_store.list_all(), [final])
