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

    def test_unknown_provider_usage_cannot_refund_tokens_at_settlement(self):
        from core.lab_budget import Budget
        budget = Budget(0, 10, 2, 1000, lambda: False)
        cap = Quota(3, 2, 1000, 0)
        budget.journal = BudgetJournal(self.db, "missing-usage", cap, cap)
        identifier = budget.start_local("CHAT", context_limit=512, output_limit=32)
        budget.settle(identifier, {"usage_known": False, "cost_known": True, "cost_usd": 0})
        reopened = BudgetJournal(self.db, "missing-usage", cap, cap)
        self.assertEqual(reopened.usage(), (0, 1, 544, 0, 1))
        with self.assertRaises(BudgetDenied):
            reopened.reserve("CHAT", Quota(0, 1, 1, 0))

    def test_deadline_cannot_be_reset_by_reopening(self):
        BudgetJournal(self.db, "task", self.total, self.child, expires=time() - 1)
        reopened = BudgetJournal(self.db, "task", self.total, self.child, expires=time() + 60)
        with self.assertRaises(BudgetDenied):
            reopened.reserve("FILE", Quota(1, 0, 0, 0))

    def test_malformed_usage_keeps_reservation_after_restart(self):
        from core.lab_budget import Budget
        for invalid in (-1, True, 1.5, None):
            with self.subTest(tokens=invalid):
                budget = Budget(0, 10, 2, 1000, lambda: False)
                cap = Quota(3, 2, 1000, 0)
                run_id = "malformed-" + repr(invalid)
                budget.journal = BudgetJournal(self.db, run_id, cap, cap)
                token = budget.start_local("CHAT", context_limit=512, output_limit=32)
                budget.settle(token, {"input_tokens": invalid, "output_tokens": 0,
                                     "cache_read_tokens": 0, "cache_write_tokens": 0, "cost_usd": 0})
                reopened = BudgetJournal(self.db, run_id, cap, cap)
                self.assertEqual(reopened.usage(), (0, 1, 544, 0, 1))
                with self.assertRaises(BudgetDenied):
                    reopened.reserve("OTHER", Quota(0, 1, 1, 0))

    def test_child_overrun_blocks_new_calls_after_restart(self):
        root = Quota(10, 10, 1000, 10000)
        child = Quota(10, 10, 100, 1000)
        journal = BudgetJournal(self.db, "overrun", root, child)
        token = journal.reserve("WEB", Quota(0, 1, 80, 800))
        journal.settle(token, tokens=120, cost_usd=0.0012)
        reopened = BudgetJournal(self.db, "overrun", root, child)
        with self.assertRaises(BudgetDenied):
            reopened.reserve("WEB", Quota(0, 1, 0, 0))
        # A delegação independente ainda respeita o saldo global.
        reopened.reserve("FILE", Quota(0, 1, 10, 10))

    def test_invalid_limits_are_rejected_before_creating_database(self):
        for quota in (Quota(-1, 1, 1, 1), Quota(True, 1, 1, 1), Quota(1, 1, float("inf"), 1)):
            with self.subTest(quota=quota), self.assertRaises(ValueError):
                BudgetJournal(self.db, "invalid", quota, quota)
        self.assertFalse(self.db.exists())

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
