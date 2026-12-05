"""C5: gateways compatíveis com OpenAI sob orçamento estrito e conformidade do orçamento persistente.

Transportes simulados (httpx.MockTransport) e SQLite temporário: nada sai da máquina, nenhuma chamada paga.
Cobre: admissão só com preço + janela + uso observado; uso desconhecido derruba a confiança; reserva de pior
caso; concorrência entre PROCESSOS no mesmo diário; queda antes/depois do despacho; liquidação duplicada;
preço inválido; cancelamento; isolamento offline.
"""
import json
import os
import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core import gateway_conformance as G  # noqa: E402
from core import secret_store  # noqa: E402
from core.ai_client import AIClient  # noqa: E402
from core.budget_journal import BudgetJournal, Quota  # noqa: E402
from core.lab_budget import Budget, RequestLimit, budget_scope  # noqa: E402
from core.model_provider import OpenAICompatProvider  # noqa: E402

FAKE_KEY = "sk-test-1234567890abcdef"
MODEL = "deepseek:deepseek-chat"
BASE = "https://api.deepseek.com/v1"


def sse(*chunks, done=True):
    lines = [f"data: {json.dumps(c)}" for c in chunks] + (["data: [DONE]"] if done else [])
    return "\n\n".join(lines) + "\n\n"


def reply(usage=True, done=True):
    chunks = [{"choices": [{"delta": {"content": "feito"}, "finish_reason": "stop"}]}]
    if usage:
        chunks.append({"choices": [], "usage": {"prompt_tokens": 100, "completion_tokens": 20}})
    body = sse(*chunks, done=done)
    requests = []

    def server(request):
        requests.append(request)
        return httpx.Response(200, content=body.encode(), headers={"content-type": "text/event-stream"})
    server.requests = requests
    return server


def config(prices=None, limits=None, extra=None):
    from core.config import get_config
    real = get_config().get
    table = {"providers.prices": prices or {}, "providers.context_limits": limits or {}, **(extra or {})}
    return Mock(get=lambda k, d=None: table[k] if k in table else real(k, d))


class GatewayCase(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.state = self.root / "gw.json"
        for target in (patch.object(G, "STATE", self.state), patch.object(secret_store, "load", return_value=""),
                       patch.dict(os.environ, {"DEEPSEEK_API_KEY": FAKE_KEY})):
            target.start()
            self.addCleanup(target.stop)

    def client(self, server):
        return AIClient(transport=Mock(), compat_provider=OpenAICompatProvider(httpx.MockTransport(server)))

    def proven(self, n=G.MIN_OBSERVED):
        for _ in range(n):
            G.observe("deepseek-chat", BASE, completed=True, usage_known=True)


class AdmissionTests(GatewayCase):
    def test_refuses_without_price_limit_or_observed_usage(self):
        with patch("core.config.get_config", return_value=config()):
            with self.assertRaisesRegex(G.GatewayRefused, "providers.prices"):
                G.reservation(MODEL, max_tokens=100, input_bytes=10)
        with patch("core.config.get_config", return_value=config({MODEL: [0.3, 1.2]})):
            with self.assertRaisesRegex(G.GatewayRefused, "context_limits"):
                G.reservation(MODEL, max_tokens=100, input_bytes=10)
        with patch("core.config.get_config", return_value=config({MODEL: [0.3, 1.2]}, {MODEL: 8000})):
            with self.assertRaisesRegex(G.GatewayRefused, "0/3"):
                G.reservation(MODEL, max_tokens=100, input_bytes=10)
            self.proven()
            plan = G.reservation(MODEL, max_tokens=100, input_bytes=10)
        self.assertEqual(plan.tokens, 8000)
        self.assertAlmostEqual(plan.usd, (7900 * 0.3 + 100 * 1.2) / 1_000_000, places=6)

    def test_invalid_price_is_never_a_price(self):
        for bad in ([-1, 1], [float("nan"), 1], ["0.3", 1], [1], None):
            with patch("core.config.get_config", return_value=config({MODEL: bad}, {MODEL: 8000})):
                self.proven()
                with self.assertRaisesRegex(G.GatewayRefused, "providers.prices"):
                    G.reservation(MODEL, max_tokens=100, input_bytes=10)

    def test_one_call_without_usage_revokes_trust(self):
        self.proven()
        G.observe("deepseek-chat", BASE, completed=True, usage_known=False)
        row = G.observed("deepseek-chat", BASE)
        self.assertEqual((row["streak"], row["missing_usage"], row["calls"]), (0, 1, G.MIN_OBSERVED + 1))
        with patch("core.config.get_config", return_value=config({MODEL: [0.3, 1.2]}, {MODEL: 8000})):
            with self.assertRaises(G.GatewayRefused):
                G.reservation(MODEL, max_tokens=100, input_bytes=10)

    def test_request_larger_than_declared_window_is_refused(self):
        self.proven()
        with patch("core.config.get_config", return_value=config({MODEL: [0.3, 1.2]}, {MODEL: 1024})):
            with self.assertRaisesRegex(G.GatewayRefused, "excede"):
                G.reservation(MODEL, max_tokens=500, input_bytes=600)
            with self.assertRaisesRegex(G.GatewayRefused, "maior que a janela"):
                G.reservation(MODEL, max_tokens=1024, input_bytes=0)

    def test_state_holds_no_key_or_content(self):
        self.proven(1)
        text = self.state.read_text(encoding="utf-8")
        self.assertNotIn(FAKE_KEY, text)
        self.assertEqual(json.loads(text), {G._key("deepseek-chat", BASE): {
            "calls": 1, "incomplete": 0, "missing_usage": 0, "streak": 1}})

    def test_endpoint_identity_cannot_inherit_other_ports_paths_or_protocols(self):
        self.proven()
        self.assertEqual(G.observed("deepseek-chat", BASE + "/")["streak"], G.MIN_OBSERVED)
        for endpoint in ("http://api.deepseek.com/v1", "https://api.deepseek.com:444/v1",
                         "https://api.deepseek.com/other", "https://another.example/v1"):
            self.assertEqual(G.observed("deepseek-chat", endpoint), {}, endpoint)
        self.assertEqual(G._key("deepseek-chat", BASE), G._key("deepseek-chat", "https://API.DEEPSEEK.COM:443/v1"))

    def test_legacy_host_record_does_not_grant_conformity(self):
        self.state.write_text(json.dumps({"api.deepseek.com|deepseek-chat": {"streak": 100}}))
        with patch("core.config.get_config", return_value=config({MODEL: [0.3, 1.2]}, {MODEL: 8000})):
            with self.assertRaises(G.GatewayRefused):
                G.reservation(MODEL, max_tokens=100, input_bytes=10)

    def test_endpoint_with_credentials_or_query_is_rejected(self):
        for endpoint in ("https://user:secret@example.test/v1", "https://example.test/v1?token=secret",
                         "https://example.test:bad/v1", "https://example.test/v1#other"):
            with self.assertRaises(G.GatewayRefused):
                G.observe("fixture", endpoint, completed=True, usage_known=True)

    def test_matrix_explains_each_provider(self):
        self.proven()
        with patch("core.config.get_config", return_value=config({MODEL: [0.3, 1.2]}, {MODEL: 8000})):
            rows = {r["model"]: r for r in G.matrix(self.state)}
        self.assertTrue(rows[MODEL]["strict"])
        self.assertTrue(rows["claude-sonnet-5"]["strict"])
        self.assertFalse(rows["groq:llama-3.3-70b-versatile"]["strict"])
        self.assertIn("providers.prices", rows["groq:llama-3.3-70b-versatile"]["reason"])


class ClientUnderBudgetTests(GatewayCase):
    def budget(self, db=None, cap=None):
        budget = Budget(usd=1.0, seconds=60, calls=5, tokens=50_000, cancel=threading.Event())
        if db is not None:
            budget.journal = BudgetJournal(db, "run", cap, cap)
        return budget

    def test_proven_gateway_reserves_worst_case_then_settles_real_usage(self):
        self.proven()
        db, cap = self.root / "b.sqlite3", Quota(10, 3, 50_000, 1_000_000)
        budget = self.budget(db, cap)
        server = reply()
        with patch("core.config.get_config", return_value=config({MODEL: [0.3, 1.2]}, {MODEL: 8000})), \
                budget_scope(budget):
            meta = self.client(server).message_with_meta(MODEL, "S", "pedido", max_tokens=100, agent="TESTE")
        self.assertEqual(meta["text"], "feito")
        self.assertEqual(budget.stop, "")
        actions, calls, tokens, micros, unknown = BudgetJournal(db, "run", cap, cap).usage()
        self.assertEqual((calls, tokens, unknown), (1, 120, 0))
        self.assertEqual(micros, 54)            # ceil((100*0.3 + 20*1.2) US$/1e6 * 1e6)
        self.assertEqual(G.observed("deepseek-chat", BASE)["streak"], G.MIN_OBSERVED + 1)

    def test_missing_usage_keeps_estimate_and_stops_next_call(self):
        self.proven()
        db, cap = self.root / "b.sqlite3", Quota(10, 3, 50_000, 1_000_000)
        budget = self.budget(db, cap)
        with patch("core.config.get_config", return_value=config({MODEL: [0.3, 1.2]}, {MODEL: 8000})), \
                budget_scope(budget):
            self.client(reply(usage=False)).message_with_meta(MODEL, "S", "pedido", max_tokens=100)
            self.assertEqual(budget.stop, "uso do provedor desconhecido")
            with self.assertRaises(RequestLimit):
                self.client(reply()).message_with_meta(MODEL, "S", "pedido", max_tokens=100)
        self.assertEqual(BudgetJournal(db, "run", cap, cap).usage()[1:], (1, 8000, 2490, 1))
        self.assertEqual(G.observed("deepseek-chat", BASE)["streak"], 0)

    def test_unconfirmed_stream_counts_as_incomplete_and_charges_estimate(self):
        self.proven()
        db, cap = self.root / "b.sqlite3", Quota(10, 3, 50_000, 1_000_000)
        budget = self.budget(db, cap)
        from core.model_provider import ProviderError
        with patch("core.config.get_config", return_value=config({MODEL: [0.3, 1.2]}, {MODEL: 8000})), \
                budget_scope(budget), self.assertRaises(ProviderError):
            self.client(reply(done=False)).message_with_meta(MODEL, "S", "pedido", max_tokens=100)
        self.assertEqual(G.observed("deepseek-chat", BASE)["incomplete"], 1)
        # queda depois do despacho: a reserva não liquidada continua cobrando a estimativa
        self.assertEqual(BudgetJournal(db, "run", cap, cap).usage()[1:4], (1, 8000, 2490))

    def test_refusal_happens_before_any_request_leaves(self):
        server = reply()
        with patch("core.config.get_config", return_value=config({MODEL: [0.3, 1.2]}, {MODEL: 8000})), \
                budget_scope(self.budget()), self.assertRaises(RequestLimit):
            self.client(server).message_with_meta(MODEL, "S", "pedido", max_tokens=100)
        self.assertEqual(server.requests, [])

    def test_budget_too_small_for_worst_case_refuses_before_dispatch(self):
        self.proven()
        server = reply()
        budget = Budget(usd=0.0001, seconds=60, calls=5, tokens=50_000, cancel=threading.Event())
        with patch("core.config.get_config", return_value=config({MODEL: [0.3, 1.2]}, {MODEL: 8000})), \
                budget_scope(budget), self.assertRaises(RequestLimit):
            self.client(server).message_with_meta(MODEL, "S", "pedido", max_tokens=100)
        self.assertEqual(server.requests, [])

    def test_cancelled_budget_never_dispatches(self):
        self.proven()
        server = reply()
        cancel = threading.Event()
        cancel.set()
        budget = Budget(usd=1, seconds=60, calls=5, tokens=50_000, cancel=cancel)
        with patch("core.config.get_config", return_value=config({MODEL: [0.3, 1.2]}, {MODEL: 8000})), \
                budget_scope(budget), self.assertRaises(RequestLimit):
            self.client(server).message_with_meta(MODEL, "S", "pedido", max_tokens=100)
        self.assertEqual(server.requests, [])

    def test_offline_mode_blocks_gateway_even_when_proven(self):
        from core.egress import EgressDenied
        self.proven()
        server = reply()
        with patch("core.egress.offline", return_value=True), self.assertRaises(EgressDenied):
            self.client(server).message_with_meta(MODEL, "S", "pedido")
        self.assertEqual(server.requests, [])


_WORKER = r"""
import sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
from core.budget_journal import BudgetDenied, BudgetJournal, Quota
cap = Quota(0, 3, 10_000, 10_000)
journal = BudgetJournal(Path(sys.argv[2]), "shared", cap, cap)
try:
    journal.reserve("W" + sys.argv[3], Quota(0, 1, 100, 100))
    print("ok")
except BudgetDenied:
    print("negado")
"""


class JournalConformanceTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.db = Path(folder.name) / "j.sqlite3"

    def test_processes_competing_for_the_same_root_never_overspend(self):
        app = str(Path(__file__).resolve().parents[1])
        BudgetJournal(self.db, "shared", Quota(0, 3, 10_000, 10_000), Quota(0, 3, 10_000, 10_000))
        procs = [subprocess.Popen([sys.executable, "-c", _WORKER, app, str(self.db), str(i)],
                                  stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True) for i in range(8)]
        outputs = [p.communicate(timeout=60)[0].strip() for p in procs]
        self.assertEqual(sorted(outputs), ["negado"] * 5 + ["ok"] * 3, outputs)
        cap = Quota(0, 3, 10_000, 10_000)
        self.assertEqual(BudgetJournal(self.db, "shared", cap, cap).usage()[1], 3)

    def test_duplicate_settlement_cannot_refund(self):
        cap = Quota(0, 2, 1000, 1000)
        journal = BudgetJournal(self.db, "r", cap, cap)
        ident = journal.reserve("A", Quota(0, 1, 500, 500))
        journal.settle(ident, tokens=10, cost_usd=0.0001)
        journal.settle(ident, tokens=0, cost_usd=0.0)          # repetida: ignorada
        self.assertEqual(journal.usage()[2:4], (10, 100))

    def test_crash_before_dispatch_keeps_reservation_charged(self):
        cap = Quota(0, 2, 1000, 1000)
        BudgetJournal(self.db, "r", cap, cap).reserve("A", Quota(0, 1, 600, 600))
        reopened = BudgetJournal(self.db, "r", cap, cap)           # "reinício" do processo
        self.assertEqual(reopened.usage()[1:4], (1, 600, 600))
        from core.budget_journal import BudgetDenied
        with self.assertRaises(BudgetDenied):
            reopened.reserve("A", Quota(0, 1, 600, 600))

    def test_gateway_reservation_validation(self):
        budget = Budget(usd=1, seconds=60, calls=5, tokens=50_000, cancel=threading.Event())
        for bad in (G.Reservation(0, 0.1, 10), G.Reservation(10, float("inf"), 10), G.Reservation(10, -1.0, 10),
                    G.Reservation(10, 1, 10)):
            with self.assertRaises(RequestLimit):
                budget.start_gateway("A", bad)
        self.assertEqual(budget.calls, 0)


if __name__ == "__main__":
    unittest.main()
