"""Reservas SQLite antes do despacho. Uma reserva sem recibo continua cobrando a estimativa."""
from contextlib import contextmanager
from dataclasses import astuple, dataclass
from math import ceil, isfinite
import sqlite3
from time import time
from uuid import uuid4


class BudgetDenied(RuntimeError):
    pass


@dataclass(frozen=True)
class Quota:
    actions: int
    calls: int
    tokens: int
    micros: int


class BudgetJournal:
    def __init__(self, path, run_id, root, child, *, expires=None):
        for quota in (root, child):
            if not isinstance(quota, Quota) or any(type(value) is not int or value < 0 for value in astuple(quota)):
                raise ValueError("Limites persistentes inválidos.")
        if any(value > maximum for value, maximum in zip(astuple(child), astuple(root))):
            raise ValueError("Limites da delegação excedem os da tarefa.")
        if expires is not None and (type(expires) not in (int, float) or not isfinite(expires)):
            raise ValueError("Prazo persistente inválido.")
        self.path, self.run_id, self.root, self.child = path, run_id, root, child
        path.parent.mkdir(parents=True, exist_ok=True)
        with self.transaction() as db:
            db.execute("CREATE TABLE IF NOT EXISTS budgets (run TEXT PRIMARY KEY, root TEXT, child TEXT, expiry REAL)")
            db.execute("""CREATE TABLE IF NOT EXISTS reservations (
                id TEXT PRIMARY KEY, run TEXT, scope TEXT, actions INTEGER, calls INTEGER,
                tokens INTEGER, micros INTEGER, settled INTEGER DEFAULT 0, unknown INTEGER DEFAULT 0)""")
            db.execute("CREATE INDEX IF NOT EXISTS reservations_run ON reservations(run, scope)")
            db.execute("INSERT OR IGNORE INTO budgets VALUES (?, ?, ?, ?)",
                       (run_id, repr(root), repr(child), expires))
            policy = db.execute("SELECT root, child, expiry FROM budgets WHERE run=?", (run_id,)).fetchone()
            if policy[:2] != (repr(root), repr(child)):
                raise BudgetDenied("Limites diferentes da execução original.")
            self.expires = policy[2]

    @contextmanager
    def transaction(self):
        db = sqlite3.connect(self.path, timeout=2, isolation_level=None)
        try:
            db.execute("PRAGMA synchronous=FULL")
            db.execute("BEGIN IMMEDIATE")
            yield db
            db.commit()
        finally:
            db.close()

    def _total(self, db, scope):
        query = """SELECT COALESCE(SUM(actions), 0), COALESCE(SUM(calls), 0),
                   COALESCE(SUM(tokens), 0), COALESCE(SUM(micros), 0),
                   COALESCE(SUM(unknown), 0) FROM reservations WHERE run=?"""
        args = (self.run_id,)
        if scope is not None:
            query += " AND scope=?"
            args += (scope,)
        return db.execute(query, args).fetchone()

    def usage(self, scope=None):
        with self.transaction() as db:
            return self._total(db, scope)

    def reserve(self, scope, charge):
        values = astuple(charge)
        if any(type(v) is not int or v < 0 for v in values):
            raise ValueError("Reserva inválida.")
        with self.transaction() as db:
            if self.expires is not None and time() >= self.expires:
                raise BudgetDenied("Prazo persistido esgotado.")
            for name, limit in ((None, self.root), (scope, self.child)):
                used = self._total(db, name)
                if (charge.calls and used[4]) or any(
                        prior + amount > cap
                        for prior, amount, cap in zip(used, values, astuple(limit))):
                    raise BudgetDenied("Limite da tarefa ou do agente esgotado.")
            identifier = uuid4().hex
            db.execute("INSERT INTO reservations (id,run,scope,actions,calls,tokens,micros) VALUES (?,?,?,?,?,?,?)",
                       (identifier, self.run_id, scope, *values))
        return identifier

    def settle(self, identifier, *, tokens, cost_usd):
        known = type(cost_usd) in (int, float) and isfinite(cost_usd) and cost_usd >= 0
        if type(tokens) is not int or tokens < 0:
            raise ValueError("Uso de tokens inválido.")
        with self.transaction() as db:
            db.execute("""UPDATE reservations SET tokens=?, micros=COALESCE(?, micros), settled=1, unknown=?
                       WHERE id=? AND run=? AND calls=1 AND settled=0""",
                       (tokens, ceil(cost_usd * 1_000_000) if known else None,
                        int(not known), identifier, self.run_id))

    def inherit(self, source_run: str) -> tuple:
        """Retomada (C2): o consumo da tarefa interrompida conta contra os limites desta. Idempotente.
        Reinício nunca devolve saldo; uso desconhecido continua desconhecido."""
        if not isinstance(source_run, str) or not source_run or source_run == self.run_id:
            raise ValueError("Tarefa de origem inválida.")
        identifier = "herdado-" + source_run + "-" + self.run_id
        with self.transaction() as db:
            if db.execute("SELECT 1 FROM reservations WHERE id=?", (identifier,)).fetchone():
                return self._total(db, None)
            prior = db.execute("""SELECT COALESCE(SUM(actions),0), COALESCE(SUM(calls),0), COALESCE(SUM(tokens),0),
                                  COALESCE(SUM(micros),0), COALESCE(SUM(unknown),0) FROM reservations WHERE run=?""",
                               (source_run,)).fetchone()
            used = self._total(db, None)
            if any(a + b > cap for a, b, cap in zip(used[:4], prior[:4], astuple(self.root))):
                raise BudgetDenied("O consumo da tarefa interrompida já esgota os limites da retomada.")
            db.execute("""INSERT INTO reservations (id,run,scope,actions,calls,tokens,micros,settled,unknown)
                          VALUES (?,?,?,?,?,?,?,1,?)""", (identifier, self.run_id, "retomada", *prior))
            return self._total(db, None)
