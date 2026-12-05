"""Envelope persistente comum a baseline, candidata e tarefas delegadas; sem provedores."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest

from core.budget_journal import BudgetJournal, Quota
from core.lab_budget import Budget, RequestLimit


class CampaignBudgetTests(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / 'budget.sqlite3'
        cap = Quota(100, 10, 10000, 50000)
        self.parent = BudgetJournal(self.path, 'campaign', cap, cap)

    def budget(self):
        return Budget(1, 30, 10, 10000, lambda: False, parent_journal=self.parent)

    def usage(self, cost):
        return {'input_tokens': 80, 'output_tokens': 20, 'cache_read_tokens': 0,
                'cache_write_tokens': 0, 'cost_usd': cost}

    def test_restarted_children_cannot_multiply_authorized_parent(self):
        first = self.budget()
        token = first.start_gateway('CHAT', SimpleNamespace(tokens=200, usd=.04))
        first.settle(token, self.usage(.03))
        second = self.budget()
        with self.assertRaises(RequestLimit):
            second.start_gateway('DATA', SimpleNamespace(tokens=200, usd=.03))
        self.assertEqual(second.calls, 0)

    def test_concurrent_children_share_atomic_limit(self):
        def admit(_):
            try:
                self.budget().start_gateway('CHAT', SimpleNamespace(tokens=200, usd=.04))
                return True
            except RequestLimit:
                return False
        with ThreadPoolExecutor(max_workers=2) as pool:
            self.assertEqual(sum(pool.map(admit, range(2))), 1)

    def test_settlement_is_bound_to_original_local_journal_and_is_idempotent(self):
        cap = Quota(10, 10, 10000, 1000000)
        old = BudgetJournal(self.path, 'old', cap, cap)
        new = BudgetJournal(self.path, 'new', cap, cap)
        budget = self.budget()
        budget.journal = old
        token = budget.start_gateway('CHAT', SimpleNamespace(tokens=200, usd=.04))
        budget.journal = new
        budget.settle(token, self.usage(.01))
        budget.settle(token, self.usage(.01))
        with self.parent.transaction() as db:
            self.assertEqual(db.execute('SELECT sum(micros) FROM reservations WHERE run=?', ('campaign',)).fetchone()[0], 10000)
            self.assertEqual(db.execute('SELECT sum(micros) FROM reservations WHERE run=?', ('old',)).fetchone()[0], 10000)
            self.assertEqual(db.execute('SELECT count(*) FROM reservations WHERE run=?', ('new',)).fetchone()[0], 0)

    def test_unknown_usage_keeps_the_parent_reservation(self):
        budget = self.budget()
        token = budget.start_gateway('CHAT', SimpleNamespace(tokens=200, usd=.04))
        budget.settle(token, {'usage_known': False})
        with self.parent.transaction() as db:
            row = db.execute('SELECT micros,unknown FROM reservations WHERE run=?', ('campaign',)).fetchone()
            self.assertEqual(row, (40000, 1))

    def test_same_parent_and_local_journal_are_charged_once(self):
        budget = self.budget()
        budget.journal = self.parent
        token = budget.start_gateway('CHAT', SimpleNamespace(tokens=200, usd=.04))
        budget.settle(token, self.usage(.01))
        with self.parent.transaction() as db:
            self.assertEqual(db.execute('SELECT count(*) FROM reservations WHERE run=?', ('campaign',)).fetchone()[0], 1)
