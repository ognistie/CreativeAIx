"""Integração offline do coordenador com artefatos reais e dados controlados."""
from hashlib import sha256
from http.client import HTTPConnection
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import tempfile
from threading import Thread
import unittest

from core.artifact_builder import build_project, build_workbook
from core.automation_files import FileActions
from core.composed_runtime import PendingOrder, Stage, UnavailableBeforeEffect, execute_graph, open_graph
from core.run_context import RunContext
from core.task_ledger import LedgerUnavailable, TaskLedger
from core.verification import bounded_content


def dispatch(run, agent, action, args, operation, minimum=3):
    result = run.execute_step(agent, action, args, operation, adaptive=False,
                              authorize_patch=lambda _: False, allow_directory=lambda _: False)
    if not result["success"] or result["evidence_level"] < minimum:
        raise ValueError("Operação sem evidência suficiente.")
    return result


class ComposedRuntimeTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name).resolve()
        self.ledger = TaskLedger(self.root / "ledger")

    def execute(self, run, plan, stages, *, resume=False, scope="fixture-v1"):
        with open_graph(run, self.ledger, "flow", plan, stages, scope=scope, resume=resume) as state:
            return execute_graph(run, plan, stages, checkpoint=state)

    def test_file_code_resumes_without_executing_verified_read_again(self):
        path = self.root / "source.txt"
        path.write_text("inventário local", encoding="utf-8")
        plan = [{"agent": "FILE"}, {"agent": "CODE", "depends_on": 1}]
        calls, stopped = [], [False]
        run = RunContext(f'Leia "{path}"', lambda: stopped[0])

        def read(_):
            calls.append("FILE")
            row = dispatch(run, "FILE", "read_file", {"path": str(path)}, FileActions()._read_file)
            stopped[0] = True
            return row["result"]

        def restore_read(digest, _):
            if bounded_content(str(path)) != digest:
                return None
            return path.read_text(encoding="utf-8")

        def build(inputs):
            calls.append("CODE")
            manifest = {"name": "inventario", "files": [{"path": "README.md", "content": inputs[1]}]}
            return dispatch(run, "CODE", "create_project", {"manifest": manifest},
                            lambda args: build_project(args["manifest"]))["artifacts"]["files"][0]

        def restore_project(receipt, inputs):
            file = Path(receipt)
            digest = sha256(inputs[1].encode()).hexdigest()
            if file.parent.parent == self.root and bounded_content(str(file)) == digest:
                return receipt
            return None

        stages = (Stage((read,), True, lambda value: sha256(value.encode()).hexdigest(), restore_read),
                  Stage((build,), False, str, restore_project))
        from unittest.mock import patch
        with patch("core.artifact_builder._default_root", return_value=self.root):
            with self.assertRaises(LedgerUnavailable):
                self.execute(run, plan, stages)
            self.assertEqual(calls, ["FILE"])
            run = RunContext(run.goal, lambda: False)
            with self.assertRaises(LedgerUnavailable):
                self.execute(run, plan, stages, resume=True, scope="escopo-modificado")
            result = self.execute(run, plan, stages, resume=True)
            self.assertEqual(Path(result[2]).read_text(encoding="utf-8"), "inventário local")
            self.assertEqual(calls, ["FILE", "CODE"])
            run = RunContext(run.goal, lambda: False)
            self.assertEqual(self.execute(run, plan, stages, resume=True), result)
            self.assertEqual(calls, ["FILE", "CODE"])

    def test_checkpoint_cannot_be_reused_or_applied_to_another_plan(self):
        run = RunContext("publicar", lambda: False)
        plan = [{"agent": "DATA"}]
        calls = []
        stages = (Stage((lambda _: calls.append(True) or 1,), receipt=int,
                        reconcile=lambda value, _: value),)
        with open_graph(run, self.ledger, "flow", plan, stages, scope="app-local") as state:
            with self.assertRaises(LedgerUnavailable):
                execute_graph(run, [{"agent": "CODE"}], stages, checkpoint=state)
            self.assertEqual(execute_graph(run, plan, stages, checkpoint=state), {1: 1})
            with self.assertRaises(LedgerUnavailable):
                execute_graph(run, plan, stages, checkpoint=state)
        with self.assertRaises(LedgerUnavailable):
            execute_graph(run, plan, stages, checkpoint=state)
        self.assertEqual(calls, [True])

    def test_pre_effect_write_failure_resumes_approved_alternative(self):
        plan = [{"agent": "DATA"}]
        target = self.root / "result.txt"
        stopped, calls = [False], []

        def unavailable(_):
            calls.append("unavailable")
            raise UnavailableBeforeEffect("capability_unavailable")

        def publish(_):
            calls.append("publish")
            target.write_text("resultado", encoding="utf-8")
            return str(target)

        def reconcile(value, _):
            return value if Path(value).read_text(encoding="utf-8") == "resultado" else None

        stages = (Stage((unavailable, publish), receipt=str, reconcile=reconcile,
                        strategies=("primary", "fallback")),)
        run = RunContext("gerar resultado", lambda: stopped[0])
        with open_graph(run, self.ledger, "flow", plan, stages, scope="fixture") as checkpoint:
            with self.assertRaises(LedgerUnavailable):
                execute_graph(run, plan, stages, checkpoint=checkpoint,
                              on_replan=lambda *_: stopped.__setitem__(0, True))
        self.assertFalse(target.exists())
        result = self.execute(RunContext(run.goal, lambda: False), plan, stages, resume=True, scope="fixture")
        self.assertEqual(result, {1: str(target)})
        self.assertEqual(calls, ["unavailable", "publish"])
        self.execute(RunContext(run.goal, lambda: False), plan, stages, resume=True, scope="fixture")
        self.assertEqual(calls, ["unavailable", "publish"])

    def test_pending_order_cannot_move_effects_or_cross_dependencies(self):
        calls = []
        read = Stage((lambda _: calls.append("read"),), True)
        effect = Stage((lambda _: calls.append("effect"),))
        plan = [{"agent": "FILE"}, {"agent": "DATA", "depends_on": 1}]
        for stages in ((read, effect), (read, read)):
            with self.assertRaises(LedgerUnavailable):
                execute_graph(RunContext("compor", lambda: False), plan, stages, pending_order=PendingOrder((2, 1)))
        self.assertEqual(calls, [])

    def test_semantic_selection_uses_only_approved_unstarted_alternatives(self):
        def unavailable(_):
            raise UnavailableBeforeEffect("view_empty")

        attempts = (unavailable, unavailable, lambda _: 7)
        stage = Stage(attempts, True, strategies=("primary", "alternate_view", "aggregate"))
        plan = [{"agent": "WEB"}]
        baseline = RunContext("Conferir saldo disponível", lambda: False)
        baseline.runtime.max_replans = 1
        with self.assertRaises(UnavailableBeforeEffect):
            execute_graph(baseline, plan, (stage,))

        candidate = RunContext(baseline.goal, lambda: False)
        candidate.runtime.max_replans = 1
        observed = []
        def chooser(goal, code, choices):
            observed.append((goal, code, choices))
            return "aggregate"
        candidate.graph_replanner = chooser
        self.assertEqual(execute_graph(candidate, plan, (stage,)), {1: 7})
        self.assertEqual(observed, [(baseline.goal, "view_empty", ("alternate_view", "aggregate"))])

        denied = RunContext(baseline.goal, lambda: False)
        denied.graph_replanner = lambda *_: "open_url"
        with self.assertRaisesRegex(LedgerUnavailable, "autorizada"):
            execute_graph(denied, plan, (stage,))

    def test_uncertain_write_never_repeats_after_restart(self):
        plan = [{"agent": "DATA"}]
        effects = []
        def write(_):
            effects.append("efeito iniciado")
            raise RuntimeError("queda")
        stage = Stage((write,), False, str, lambda receipt, inputs: receipt)
        with self.assertRaises(RuntimeError):
            self.execute(RunContext("publicar", lambda: False), plan, (stage,))
        with self.assertRaisesRegex(LedgerUnavailable, "incerto"):
            self.execute(RunContext("publicar", lambda: False), plan, (stage,), resume=True)
        self.assertEqual(effects, ["efeito iniciado"])

    def test_registered_observer_recovers_effect_without_repeating_write(self):
        plan = [{"agent": "FILE"}]
        target = self.root / "copied.txt"
        expected = sha256(b"conteudo").hexdigest()
        calls = []
        def write(_):
            calls.append("write")
            target.write_bytes(b"conteudo")
            raise RuntimeError("queda apos efeito")
        def observe(_):
            calls.append("observe")
            return str(target) if target.exists() else None
        def reconcile(receipt, _):
            return receipt if bounded_content(receipt) == expected else None
        stage = Stage((write,), receipt=str, reconcile=reconcile, recover=observe)
        with self.assertRaises(RuntimeError):
            self.execute(RunContext("copiar", lambda: False), plan, (stage,))
        result = self.execute(RunContext("copiar", lambda: False), plan, (stage,), resume=True)
        self.assertEqual(result, {1: str(target)})
        self.assertEqual(calls, ["write", "observe"])
        target.write_bytes(b"adulterado")
        with self.assertRaises(LedgerUnavailable):
            self.execute(RunContext("copiar", lambda: False), plan, (stage,), resume=True)
        self.assertEqual(calls, ["write", "observe"])

    def test_web_data_recovers_read_strategy_and_creates_real_workbook(self):
        body = b"Produto,Saldo\nFita,7\n"
        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                self.send_response(200)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
            def log_message(self, *_):
                pass
        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        worker = Thread(target=server.serve_forever, daemon=True)
        worker.start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        read_attempts = []
        run = RunContext("Importar a tabela do servidor de teste", lambda: False)

        def empty(_):
            raise UnavailableBeforeEffect("vista vazia na fixture")

        def observe(_):
            http = HTTPConnection("127.0.0.1", server.server_port, timeout=2)
            try:
                http.request("GET", "/fixture.csv")
                response = http.getresponse()
                self.assertEqual(response.status, 200)
                got = response.read(128)
                self.assertEqual(got, body)
                read_attempts.append(got)
                return got.decode()
            finally:
                http.close()

        def sheet(inputs):
            header, row = [line.split(",") for line in inputs[1].splitlines()]
            row[1] = int(row[1])
            manifest = {"name": "Importacao", "sheets": [{"title": "Saldo", "rows": [header, row]}]}
            return dispatch(run, "DATA", "create_workbook", {"manifest": manifest},
                            lambda args: build_workbook(args["manifest"]))["artifacts"]["files"][0]

        from openpyxl import load_workbook
        from unittest.mock import patch
        with patch("core.artifact_builder._default_root", return_value=self.root):
            result = execute_graph(run, [{"agent": "WEB"}, {"agent": "DATA", "depends_on": 1}],
                                   (Stage((empty, observe), True), Stage((sheet,))))
        workbook = load_workbook(result[2], read_only=True)
        try:
            self.assertEqual(list(workbook.active.values), [("Produto", "Saldo"), ("Fita", 7)])
        finally:
            workbook.close()
        self.assertEqual(len(read_attempts), 1)
        self.assertEqual(run.runtime.replans, 1)
