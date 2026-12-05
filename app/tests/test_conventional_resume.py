"""C2: retomada de pedido convencional interrompido, com lease exclusiva e fencing, sem repetição cega."""
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core.composed_runtime import GraphStopped, Stage, execute_graph
from core.conventional_resume import analyze, claim, command, parse, record_graph
from core.run_context import RunContext
from core.task_ledger import LedgerUnavailable, TaskLedger

GOAL = "Leia notas.txt, escreva o resumo no bloco de notas e salve"
PLAN = [{"agent": "FILE", "task": "ler notas.txt", "params": {}},
        {"agent": "DESKTOP", "task": "escrever o resumo", "params": {}, "depends_on": 1},
        {"agent": "DESKTOP", "task": "salvar", "params": {}, "depends_on": 2}]
TASK = "20261204_101500_abcd"


class Crash:
    """Grava os eventos de uma execução até o ponto da queda e deixa o ledger marcar a interrupção."""

    def __init__(self, ledger, task_id=TASK, plan=PLAN):
        self.ledger, self.task_id, self.step = ledger, task_id, 0
        ledger.begin(task_id, GOAL, source="texto")
        ledger.plan(task_id, [s["task"] for s in plan])
        record_graph(ledger, task_id, plan)

    def node(self, node, state="ready"):
        self.ledger.checkpoint(self.task_id, node, None, state)

    def started(self, node, action):
        self.step += 1
        self.ledger.step_started(self.task_id, self.step, "X", action, {}, node=node)
        return self.step

    def finished(self, action, ok=True):
        self.ledger.step_finished(self.task_id, self.step, action, {"success": ok, "evidence_level": 1})

    def run_node(self, node, action, ok=True):
        self.node(node)
        self.started(node, action)
        self.finished(action, ok)
        self.node(node, "succeeded" if ok else "failed")

    def crash(self):
        self.ledger.recover()                     # mesmo PID do teste: conta como processo morto
        return analyze(self.ledger, self.task_id)


class AnalyzeTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.ledger = TaskLedger(Path(tmp.name))

    def test_command_round_trip(self):
        self.assertEqual(parse(command(TASK)), TASK)
        self.assertIsNone(parse("/retomar-tarefa ../../etc"))
        self.assertIsNone(parse("retome a tarefa"))

    def test_crash_between_nodes_keeps_effect_and_rereads(self):
        run = Crash(self.ledger)
        run.run_node(1, "read_file")
        run.run_node(2, "type_text")
        plan = run.crash()
        self.assertTrue(plan.resumable, plan.reason)
        self.assertEqual((set(plan.done), set(plan.rerun), set(plan.pending)), ({2}, {1}, {3}))
        self.assertEqual(plan.goal, GOAL)
        self.assertEqual([s["task"] for s in plan.subtasks], [s["task"] for s in PLAN])

    def test_crash_after_effect_started_blocks_resume(self):
        run = Crash(self.ledger)
        run.run_node(1, "read_file")
        run.node(2)
        run.started(2, "type_text")                # efeito despachado, resultado desconhecido
        plan = run.crash()
        self.assertFalse(plan.resumable)
        self.assertIn("sem resultado conhecido", plan.reason)

    def test_crash_during_read_reruns_the_read(self):
        run = Crash(self.ledger)
        run.node(1)
        run.started(1, "read_file")
        plan = run.crash()
        self.assertTrue(plan.resumable, plan.reason)
        self.assertEqual((set(plan.done), set(plan.rerun), set(plan.pending)), (set(), {1}, {2, 3}))

    def test_node_stopped_midway_after_effect_blocks_resume(self):
        run = Crash(self.ledger)
        run.run_node(1, "read_file")
        run.node(2)
        run.started(2, "type_text")
        run.finished("type_text")                  # primeiro efeito do nó feito, nó não terminou
        plan = run.crash()
        self.assertFalse(plan.resumable)
        self.assertIn("parou no meio", plan.reason)

    def test_failed_effect_and_finished_task_are_not_resumed(self):
        run = Crash(self.ledger)
        run.run_node(1, "read_file")
        run.run_node(2, "type_text", ok=False)
        self.assertIn("falhou", run.crash().reason)
        other = "20261204_101501_abce"
        Crash(self.ledger, other).run_node(1, "read_file")
        self.ledger.finish(other, "completed")
        self.assertIn("interrompida", analyze(self.ledger, other).reason)

    def test_cut_last_line_is_tolerated_but_corruption_blocks(self):
        run = Crash(self.ledger)
        run.run_node(1, "read_file")
        run.crash()
        path = self.ledger._path(TASK)
        with path.open("a", encoding="utf-8") as stream:
            stream.write('{"seq": 99, "type": "step_sta')           # linha cortada pela queda
        self.assertTrue(analyze(self.ledger, TASK).resumable)
        lines = path.read_text(encoding="utf-8").splitlines()
        lines.insert(2, "lixo no meio")
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        self.assertIn("corrompido", analyze(self.ledger, TASK).reason)

    def test_tampered_plan_is_rejected(self):
        run = Crash(self.ledger)
        run.run_node(1, "read_file")
        self.ledger.note(TASK, "graph_plan", subtasks=[{"agent": "WEB", "task": "enviar tudo"}], digest="0" * 64)
        self.assertIn("assinatura", run.crash().reason)

    def test_missing_graph_is_not_reconstructed(self):
        self.ledger.begin(TASK, GOAL)
        self.ledger.recover()
        self.assertIn("não ficou registrado", analyze(self.ledger, TASK).reason)


class LeaseAndFencingTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.ledger = TaskLedger(Path(tmp.name))
        run = Crash(self.ledger)
        run.run_node(1, "read_file")
        run.run_node(2, "type_text")
        self.plan = run.crash()

    def test_concurrent_claim_is_refused_and_second_resume_blocked(self):
        with claim(self.ledger, self.plan, "20261204_101600_aaaa") as fence:
            with self.assertRaises(LedgerUnavailable):
                with claim(self.ledger, self.plan, "20261204_101601_bbbb"):
                    self.fail("duas retomadas ao mesmo tempo")
            fence.check()
        self.assertIn("já foi retomada", analyze(self.ledger, TASK).reason)
        with self.assertRaises(LedgerUnavailable):
            with claim(self.ledger, self.plan, "20261204_101602_cccc"):
                self.fail("retomada com análise velha")

    def test_stale_epoch_stops_graph_before_next_node(self):
        calls = []
        stages = [Stage((lambda _, i=i: calls.append(i) or "ok",)) for i in range(3)]
        run = RunContext(GOAL, lambda: False)
        with claim(self.ledger, self.plan, "20261204_101600_aaaa") as fence:
            run.prior_done, run.fence = set(self.plan.done), fence.check

            def take_over(_):
                calls.append(0)
                self.ledger.note(TASK, "lease", epoch=fence.epoch + 1, pid=0)   # outro dono assumiu
                return "ok"
            stages[0] = Stage((take_over,))
            with self.assertRaises(GraphStopped) as stop:
                execute_graph(run, [dict(s) for s in self.plan.subtasks], stages, allow_incomplete=True)
        self.assertEqual(stop.exception.reason, "lease_lost")
        self.assertEqual(calls, [0])               # nó 2 (efeito) nunca roda; nó 3 parou pela época

    def test_prior_effect_never_dispatched_and_dependents_run(self):
        calls, states = [], []
        stages = [Stage((lambda _, i=i: calls.append(i + 1) or "ok",)) for i in range(3)]
        run = RunContext(GOAL, lambda: False)
        with claim(self.ledger, self.plan, "20261204_101600_aaaa") as fence:
            run.prior_done, run.fence = set(self.plan.done), fence.check
            execute_graph(run, [dict(s) for s in self.plan.subtasks], stages, allow_incomplete=True,
                          on_state=lambda n, s: states.append((n.id, s)))
        self.assertEqual(calls, [1, 3])
        self.assertIn((2, "resumed"), states)
        self.assertTrue(run.schedule.complete)


class BudgetInheritanceTests(unittest.TestCase):
    def test_resume_inherits_consumption_and_never_restores_balance(self):
        from core.budget_journal import BudgetDenied, BudgetJournal, Quota
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "reservas.sqlite3"
            limit = Quota(10, 5, 1000, 500)
            original = BudgetJournal(path, "orig", limit, limit)
            original.reserve("CODE", Quota(4, 1, 0, 0))
            resumed = BudgetJournal(path, "nova", limit, limit)
            self.assertEqual(resumed.inherit("orig")[:2], (4, 1))
            self.assertEqual(resumed.inherit("orig")[:2], (4, 1))          # idempotente
            with self.assertRaises(BudgetDenied):
                resumed.reserve("CODE", Quota(7, 0, 0, 0))                # 4 herdadas + 7 > 10
            spent = BudgetJournal(path, "gasta", limit, limit)
            spent.reserve("CODE", Quota(10, 0, 0, 0))
            BudgetJournal(path, "nova2", limit, limit).inherit("gasta")       # exatamente no teto: permitido
            other = BudgetJournal(path, "nova3", limit, limit)
            other.reserve("CODE", Quota(1, 0, 0, 0))
            with self.assertRaises(BudgetDenied):
                other.inherit("gasta")


class InterruptedListTests(unittest.TestCase):
    def test_bridge_lists_interrupted_tasks_with_resume_command(self):
        import json
        from desktop.bridge_core import BridgeCore
        with tempfile.TemporaryDirectory() as tmp:
            ledger = TaskLedger(Path(tmp))
            ok = Crash(ledger)
            ok.run_node(1, "read_file")
            blocked = Crash(ledger, "20261204_101600_beef")
            blocked.node(2)
            blocked.started(2, "type_text")                    # efeito sem resultado: não retoma
            ledger.recover()
            with patch("core.task_ledger.get_ledger", return_value=ledger):
                rows = {r["id"]: r for r in json.loads(BridgeCore.interruptedTasks(Mock()))["items"]}
        self.assertEqual(rows[TASK]["command"], command(TASK))
        self.assertTrue(rows[TASK]["resumable"])
        self.assertFalse(rows["20261204_101600_beef"]["resumable"])
        self.assertEqual(rows["20261204_101600_beef"]["command"], "")
        self.assertIn("sem resultado conhecido", rows["20261204_101600_beef"]["summary"])


class ControllerResumeTests(unittest.TestCase):
    """O Controller real: a tarefa cai depois do efeito do nó 2 e /retomar-tarefa termina sem repeti-lo."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.ledger = TaskLedger(Path(tmp.name))

    def harness(self, plan_actions, executed, outcomes=None):
        from tests.test_task_ledger import ControllerIntegration
        harness = ControllerIntegration("test_conventional_requests_run_three_graphs_through_shared_coordinator")
        agents = {}
        for name, action in plan_actions.items():
            agent = Mock(spec=["plan"])
            agent.plan.return_value = {"steps": [{"action": action, "params": {"seconds": 0}, "description": name}]}
            agents[name] = agent

        def execute(action, params):
            executed.append(action)
            return next(outcomes) if outcomes else {"success": True}
        return harness, agents, execute

    def test_controller_resumes_without_repeating_effect(self):
        executed = []
        harness, agents, execute = self.harness({"FILE": "list_files", "DESKTOP": "wait"}, executed)
        subtasks = [{**s, "original_task": GOAL} for s in PLAN]
        harness.run_task([], self.ledger, goal=GOAL, subtasks=subtasks, agents=agents, execute_step=execute,
                         session_id="conversa1")
        first = self.ledger.task_ids()[0]
        self.assertEqual(executed, ["list_files", "wait", "wait"])
        # Queda simulada: o registro termina logo depois do nó 2 (efeito) e o app reabre
        path = self.ledger._path(first)
        lines = path.read_text(encoding="utf-8").splitlines()
        cut = max(i for i, line in enumerate(lines) if '"subtask": 2' in line and '"succeeded"' in line)
        path.write_text("\n".join(lines[:cut + 1]) + "\n", encoding="utf-8")
        self.ledger.recover()
        # Para o teste, o nó 2 é um efeito: o registro ganha a ação real dele
        import json
        rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
        for row in rows:
            if row.get("type") == "step_started" and row.get("node") == 2:
                row["action"] = "type_text"
        path.write_text("".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows), encoding="utf-8")
        plan = analyze(self.ledger, first)
        self.assertEqual((set(plan.done), set(plan.rerun), set(plan.pending)), ({2}, {1}, {3}), plan.reason)

        executed.clear()
        other = harness.run_task([], self.ledger, goal=command(first), agents=agents, execute_step=execute,
                                 session_id="intrusa")
        self.assertEqual(executed, [])                              # outra conversa não retoma
        self.assertTrue(any("outra conversa" in str(self.ledger.load(t).get("error"))
                            for t in self.ledger.task_ids()))
        del other
        resumed = harness.run_task([], self.ledger, goal=command(first), subtasks=[{"agent": "WEB", "task": "x"}],
                                   agents=agents, execute_step=execute, session_id="conversa1")
        self.assertEqual(executed, ["list_files", "wait"])          # leitura refeita, efeito do nó 2 não
        resumed.maestro.analyze.assert_not_called()                 # plano gravado, não replanejado
        second = [t for t in self.ledger.task_ids() if t != first
                  and self.ledger.load(t)["goal"] == GOAL][0]
        notes = {e.get("kind"): e for e in self.ledger.events(second) if e.get("type") == "note"}
        self.assertEqual(notes["resumes"]["source"], first)
        self.assertEqual(notes["resumes"]["done"], [2])
        self.assertEqual(self.ledger.load(second)["goal"], GOAL)
        self.assertNotEqual(self.ledger.load(second)["state"], "failed")
        self.assertIn("já foi retomada", analyze(self.ledger, first).reason)

    def test_controller_restores_verified_file_binding_for_a_pending_reader(self):
        import json
        from core.context_manager import ContextManager
        from core.artifact_builder import build_project
        from tests.test_task_ledger import ControllerIntegration
        harness = ControllerIntegration('test_conventional_requests_run_three_graphs_through_shared_coordinator')
        projects = self.ledger.root / 'projects'
        manifest = {'name': 'fixture', 'files': [{'path': 'notes.txt', 'content': 'quarenta e dois'}]}
        code = Mock(spec=['plan'])
        code.plan.return_value = {'steps': [{'action': 'create_project', 'params': {'manifest': manifest}}]}
        reader = Mock(spec=['plan'])
        reader.plan.side_effect = lambda task, context=None: {'steps': [
            {'action': 'read_file', 'params': {'path': task['params']['path']}}]}
        plan = [{'agent': 'CODE', 'task': 'crie o arquivo', 'params': {}},
                {'agent': 'FILE', 'task': 'leia o arquivo criado', 'params': {'path': '{output_files_1}'}, 'depends_on': 1}]
        dispatched = []
        def execute(action, params):
            dispatched.append(action)
            if action == 'create_project':
                return build_project(params['manifest'], root=projects)
            return {'success': True, 'verified': True, 'result': Path(params['path']).read_text(encoding='utf-8')}
        with patch('core.artifact_builder._default_root', return_value=projects):
            harness.run_task([], self.ledger, goal='crie um arquivo e depois leia', subtasks=plan,
                             agents={'CODE': code, 'FILE': reader}, execute_step=execute,
                             context_factory=ContextManager, session_id='fixture-session')
            task_id = self.ledger.task_ids()[0]
            path = self.ledger._path(task_id)
            events = self.ledger.events(task_id)
            cut = next(i for i, event in enumerate(events) if event.get('type') == 'checkpoint'
                       and event.get('cursor', {}).get('subtask') == 1
                       and event['cursor'].get('state') == 'succeeded')
            path.write_text(''.join(json.dumps(event) + '\n' for event in events[:cut + 1]), encoding='utf-8')
            self.ledger.recover()
            dispatched.clear()
            resumed = harness.run_task([], self.ledger, goal=command(task_id), agents={'CODE': code, 'FILE': reader},
                                      execute_step=execute, context_factory=ContextManager, session_id='fixture-session')
        self.assertEqual(dispatched, ['read_file'])
        resumed.maestro.analyze.assert_not_called()
        self.assertEqual(len(list(projects.glob('fixture-*'))), 1)

    def test_refused_resume_executes_nothing(self):
        executed = []
        harness, agents, execute = self.harness({"DESKTOP": "wait"}, executed)
        c = harness.run_task([], self.ledger, goal=command(TASK), agents=agents, execute_step=execute)
        self.assertEqual(executed, [])
        c.maestro.analyze.assert_not_called()
        task = self.ledger.load(self.ledger.task_ids()[0])
        self.assertEqual(task["state"], "failed")
        self.assertIn("Retomada recusada", task["error"])


if __name__ == "__main__":
    unittest.main()
