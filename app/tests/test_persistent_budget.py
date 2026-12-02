"""Teste de limites combinados, retomada e liquidação do orçamento persistido."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
from time import time
import unittest

from core.budget_journal import BudgetDenied, BudgetJournal, Quota
from core.run_context import RunContext


class PersistentBudgetTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.db = self.root / "quota.sqlite3"
        self.total = Quota(3, 2, 300, 1000)
        self.child = Quota(2, 1, 200, 700)

    def journal(self):
        return BudgetJournal(self.db, "task", self.total, self.child)

    def test_reopen_keeps_debit_and_settlement_is_idempotent(self):
        journal = self.journal()
        token = journal.reserve("FILE", Quota(0, 1, 180, 600))
        reopened = self.journal()
        self.assertEqual(reopened.usage(), (0, 1, 180, 600, 0))
        with self.assertRaises(BudgetDenied):
            reopened.reserve("FILE", Quota(0, 1, 10, 10))
        reopened.settle(token, tokens=100, cost_usd=0.0004)
        reopened.settle(token, tokens=1, cost_usd=0)
        self.assertEqual(reopened.usage(), (0, 1, 100, 400, 0))
        another = reopened.reserve("WEB", Quota(0, 1, 180, 600))
        reopened.settle(another, tokens=150, cost_usd=None)
        self.assertEqual(reopened.usage(), (0, 2, 250, 1000, 1))

    def test_parallel_delegates_share_root_limit(self):
        journal = self.journal()
        def spend(scope):
            try:
                journal.reserve(scope, Quota(1, 0, 0, 0))
            except BudgetDenied:
                return False
            return True
        with ThreadPoolExecutor(max_workers=4) as pool:
            self.assertEqual(sum(pool.map(spend, ("A", "B", "C", "D"))), 3)

    def test_deadline_cannot_be_reset_by_reopening(self):
        BudgetJournal(self.db, "task", self.total, self.child, expires=time() - 1)
        reopened = BudgetJournal(self.db, "task", self.total, self.child, expires=time() + 60)
        with self.assertRaises(BudgetDenied):
            reopened.reserve("FILE", Quota(1, 0, 0, 0))

    def test_runtime_checks_persisted_action_limit_before_dispatch(self):
        run = RunContext("listar arquivos", lambda: False, task_id="task")
        run.bind_budget_journal(self.root, {"actions": 1})
        dispatched = []
        for expected in ("operational", "budget_limit"):
            result = run.execute_step("FILE", "list_files", {},
                                      lambda p: (dispatched.append(p) or {"success": True}),
                                      authorize_patch=lambda _: False, allow_directory=lambda _: False)
            self.assertEqual(result["outcome"], expected)
        self.assertEqual(len(dispatched), 1)
