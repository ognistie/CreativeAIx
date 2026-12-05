"""GraphPatch (C1): mudança estrutural do grafo proposta por transporte simulado, decidida em código."""
from copy import deepcopy
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core.composed_runtime import GraphStopped, Stage, StageOutcome, execute_graph
from core.graph_patch import MAX_NODES, MAX_PATCHES, GraphPatch, PatchRejected, apply_patch, graph_digest
from core.run_context import RunContext
from core.task_ledger import TaskLedger

AGENTS = {"FILE", "DATA", "CODE", "WEB", "DESKTOP"}
GOAL = "Leia notas.txt e faça um resumo em planilha"


def plan():
    return [{"agent": "FILE", "task": "ler notas.txt", "params": {}},
            {"agent": "DATA", "task": "resumir em planilha", "params": {}, "depends_on": 1},
            {"agent": "CODE", "task": "gerar relatório", "params": {}, "depends_on": 2}]


def proposal(subtasks, **ops):
    return {"base": graph_digest(subtasks), "reason": "alternativa local após falha", **ops}


def apply(subtasks, data, completed=(), started=()):
    return apply_patch(subtasks, GraphPatch.parse(data), completed=set(completed), started=set(started),
                       original=GOAL, allowed_agents=AGENTS)


class ApplyPatchTests(unittest.TestCase):
    def test_structural_patch_adds_alternative_and_rewires_by_replacing_pending_node(self):
        subtasks = plan()
        new, removed = apply(subtasks, proposal(subtasks, remove=[3], add=[
            {"agent": "CODE", "task": "gerar relatório a partir do texto lido", "requires": [1]}]),
            completed={1, 2})
        self.assertEqual(removed, {3})
        self.assertTrue(new[2]["removed"])
        self.assertEqual(new[3]["depends_on"], 1)
        self.assertTrue(new[3]["patched"])
        self.assertEqual(subtasks, plan())              # o plano recebido nunca muda

    def test_stale_patch_is_rejected(self):
        subtasks = plan()
        data = proposal(subtasks, add=[{"agent": "FILE", "task": "ler cópia de notas.txt"}])
        subtasks[1]["task"] = "outra versão"
        with self.assertRaisesRegex(PatchRejected, "obsoleto"):
            apply(subtasks, data)

    def test_completed_or_started_nodes_cannot_change(self):
        subtasks = plan()
        with self.assertRaisesRegex(PatchRejected, "pendentes"):
            apply(subtasks, proposal(subtasks, replace=[{"node": 1, "with": {"agent": "FILE", "task": "x"}}]),
                  completed={1})
        with self.assertRaisesRegex(PatchRejected, "pendentes"):
            apply(subtasks, proposal(subtasks, remove=[2]), started={2})

    def test_cycle_or_forward_dependency_is_rejected(self):
        subtasks = plan()
        with self.assertRaisesRegex(PatchRejected, "acíclico"):
            apply(subtasks, proposal(subtasks, replace=[{"node": 2, "with": {
                "agent": "DATA", "task": "resumir", "requires": [3]}}]))
        with self.assertRaisesRegex(PatchRejected, "acíclico"):
            apply(subtasks, proposal(subtasks, add=[{"agent": "DATA", "task": "resumir", "requires": [4]}]))

    def test_dependents_of_removed_node_block_the_patch(self):
        subtasks = plan()
        with self.assertRaisesRegex(PatchRejected, "removido"):
            apply(subtasks, proposal(subtasks, remove=[2]))

    def test_new_scope_is_rejected_unknown_agent_and_unrequested_effect(self):
        subtasks = plan()
        with self.assertRaisesRegex(PatchRejected, "disponível"):
            apply_patch(subtasks, GraphPatch.parse(proposal(subtasks, add=[{"agent": "VISION", "task": "olhar"}])),
                        completed=set(), started=set(), original=GOAL, allowed_agents={"FILE", "DATA", "CODE"})
        with self.assertRaisesRegex(PatchRejected, "políticas"):
            apply(subtasks, proposal(subtasks, add=[
                {"agent": "WEB", "task": "enviar o resumo por e-mail para a equipe"}]))

    def test_shape_limits(self):
        subtasks = plan()
        with self.assertRaises(PatchRejected):
            GraphPatch.parse({**proposal(subtasks, add=[{"agent": "FILE", "task": "x"}]), "code": "rm -rf"})
        with self.assertRaisesRegex(PatchRejected, "vazio"):
            GraphPatch.parse(proposal(subtasks))
        with self.assertRaisesRegex(PatchRejected, str(MAX_NODES)):
            apply(subtasks, proposal(subtasks, add=[{"agent": "FILE", "task": f"ler parte {i}"}
                                                    for i in range(MAX_NODES)]))
        with self.assertRaisesRegex(PatchRejected, "todo o trabalho"):
            apply(subtasks, proposal(subtasks, remove=[1, 2, 3]))


class ExecuteGraphPatchTests(unittest.TestCase):
    """Transporte simulado: o proponente devolve JSON como o modelo devolveria."""

    def setUp(self):
        self.calls, self.patches, self.states = [], [], []

    def run_graph(self, subtasks, behaviour, patcher, stop=None):
        run = RunContext(GOAL, stop or (lambda: False))
        run.allowed_agents = set(AGENTS)

        def stage_for(index):
            def attempt(inputs, index=index):
                agent = subtasks[index]["agent"]
                self.calls.append(index + 1)
                return behaviour(index + 1, subtasks[index], inputs)
            return Stage((attempt,))
        stages = [stage_for(i) for i in range(len(subtasks))]
        completed = execute_graph(run, subtasks, stages, allow_incomplete=True, patcher=patcher,
                                  stage_for=stage_for, on_state=lambda n, s: self.states.append((n.id, s)),
                                  on_patch=lambda p, removed: self.patches.append((p, removed)))
        return run, completed

    def test_failed_node_receives_integrated_structural_patch(self):
        subtasks = plan()
        original = deepcopy(subtasks)

        def behaviour(node, sub, inputs):
            if node == 2:
                return StageOutcome.FAILED
            return f"ok:{node}:{sorted(inputs)}"

        def patcher(state):
            self.assertEqual(state["failed"], 2)
            self.assertEqual(state["completed"], [1])
            return json.loads(json.dumps(proposal(state["plan"], evidence="planilha indisponível", remove=[3], add=[
                {"agent": "CODE", "task": "gerar relatório em texto", "requires": [1]}])))

        run, completed = self.run_graph(subtasks, behaviour, patcher)
        self.assertEqual(self.calls, [1, 2, 4])          # o nó concluído não repete; o removido não roda
        self.assertEqual(completed[1], "ok:1:[]")
        self.assertEqual(completed[4], "ok:4:[1]")       # o nó novo recebeu a entrada do nó 1
        self.assertNotIn(3, completed)
        self.assertEqual(len(subtasks), 4)
        self.assertTrue(subtasks[2]["removed"])
        self.assertEqual(subtasks[:2], original[:2])
        patch_obj, removed = self.patches[0]
        self.assertEqual(removed, [3])
        self.assertEqual(patch_obj.evidence, "planilha indisponível")
        self.assertIs(run.schedule.nodes[3].id, 4)

    def test_invalid_patch_leaves_graph_unchanged(self):
        subtasks = plan()
        before = deepcopy(subtasks)
        stale = proposal([{"agent": "FILE", "task": "plano antigo"}], add=[{"agent": "FILE", "task": "ler"}])
        _, completed = self.run_graph(subtasks, lambda n, s, i: StageOutcome.FAILED if n == 2 else "ok",
                                      lambda state: stale)
        self.assertEqual(subtasks, before)
        self.assertEqual(self.calls, [1, 2])
        self.assertIsNone(self.patches[0][0])
        self.assertIn("obsoleto", self.patches[0][1])
        self.assertEqual(set(completed), {1})

    def test_proposer_without_alternative_and_patch_ceiling(self):
        subtasks = plan()
        _, completed = self.run_graph(subtasks, lambda n, s, i: StageOutcome.FAILED if n == 2 else "ok",
                                      lambda state: None)
        self.assertEqual(self.patches, [])
        self.calls.clear()
        subtasks = plan()
        asked = []

        def always_fail(node, sub, inputs):
            return "ok" if node == 1 else StageOutcome.FAILED

        def patcher(state):
            asked.append(state["failed"])
            return proposal(state["plan"], add=[{"agent": "DATA", "task": "resumir de outro jeito", "requires": [1]}])

        self.run_graph(subtasks, always_fail, patcher)
        self.assertEqual(len(asked), MAX_PATCHES)
        self.assertEqual(len([p for p, _ in self.patches if p]), MAX_PATCHES)
        self.assertEqual(len(subtasks), 3 + MAX_PATCHES)

    def test_cancellation_during_proposal_discards_patch(self):
        subtasks = plan()
        stopped = [False]

        def patcher(state):
            stopped[0] = True                            # cancelado enquanto o modelo pensava
            return proposal(state["plan"], add=[{"agent": "DATA", "task": "resumir", "requires": [1]}])

        with self.assertRaises(GraphStopped):
            self.run_graph(subtasks, lambda n, s, i: StageOutcome.FAILED if n == 2 else "ok", patcher,
                           stop=lambda: stopped[0])
        self.assertEqual(len(subtasks), 3)
        self.assertEqual(self.patches, [])

    def test_concurrent_mutation_makes_proposal_stale(self):
        subtasks = plan()

        def patcher(state):
            data = proposal(state["plan"], add=[{"agent": "DATA", "task": "resumir", "requires": [1]}])
            subtasks[2]["task"] = "alterado por outra thread"     # o grafo mudou depois da proposta
            return data

        self.run_graph(subtasks, lambda n, s, i: StageOutcome.FAILED if n == 2 else "ok", patcher)
        self.assertEqual(len(subtasks), 3)
        self.assertIn("obsoleto", self.patches[0][1])

    def test_patcher_requires_mutable_plan_and_no_durable_checkpoint(self):
        run = RunContext(GOAL, lambda: False)
        stage = Stage((lambda _: "ok",))
        with self.assertRaises(ValueError):
            execute_graph(run, tuple(plan()), (stage,) * 3, patcher=lambda s: None, stage_for=lambda i: stage)
        with self.assertRaises(ValueError):
            execute_graph(run, plan(), [stage] * 3, patcher=lambda s: None)


class ControllerGraphPatchTests(unittest.TestCase):
    """O Controller real com agentes falsos: a falha do nó 2 vira um patch registrado no ledger."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.ledger = TaskLedger(Path(self.tmp.name))

    def test_controller_integrates_patch_and_records_it(self):
        from tests.test_task_ledger import ControllerIntegration
        harness = ControllerIntegration("test_conventional_requests_run_three_graphs_through_shared_coordinator")
        subtasks = [{"agent": "DESKTOP", "task": "primeira etapa", "params": {}, "original_task": "fazer"},
                    {"agent": "DESKTOP", "task": "segunda etapa", "params": {}, "original_task": "fazer",
                     "depends_on": 1}]
        settings = {"execution.model_budget_usd": 1.0, "execution.run_limit_s": 60,
                    "execution.model_replan": True, "execution.graph_patch": True}
        config = Mock(get=lambda key, default=None: settings.get(key, default),
                      get_model=lambda role: "modelo-simulado")
        proposals = []

        def transport(client, model, objective, state, agents):
            # Transporte simulado do Maestro: nenhuma chamada paga
            proposals.append((model, objective, state, set(agents)))
            return proposal(state["plan"], evidence="etapa 2 falhou",
                            add=[{"agent": "DESKTOP", "task": "segunda etapa por outro caminho", "requires": [1]}])

        outcomes = iter([{"success": True}, {"success": False, "error": "janela sumiu"}, {"success": True}])
        with patch("core.objective_replanner.propose_graph_patch", side_effect=transport),                 patch("core.egress.offline", return_value=False):
            c = harness.run_task([], self.ledger, subtasks=subtasks, config=config,
                                 steps=[{"action": "wait", "params": {"seconds": 0}, "description": "passo"}],
                                 execute_step=lambda a, p: next(outcomes))
        self.assertEqual(len(proposals), 1)
        model, objective, state, agents = proposals[0]
        self.assertEqual((model, state["failed"], state["completed"]), ("modelo-simulado", 2, [1]))
        self.assertEqual(agents, {"DESKTOP"})
        task_id = self.ledger.task_ids()[0]
        notes = {e.get("kind"): e for e in self.ledger.events(task_id) if e.get("type") == "note"}
        self.assertEqual(notes["graph_patch"]["removed"], [])
        self.assertEqual(notes["graph_patch"]["evidence"], "etapa 2 falhou")
        self.assertEqual(notes["graph_recovered"]["superseded"], [2])
        task = self.ledger.load(task_id)
        self.assertEqual([s["node"] for s in task["steps_done"]], [1, 3])
        self.assertEqual([s["node"] for s in task["steps_failed"]], [2])   # a falha original fica registrada
        self.assertNotEqual(task["state"], "failed")
        self.assertEqual(c.engine.execute.call_count, 3)    # etapa 1, etapa 2 (falhou), etapa nova


    def test_controller_rejected_patch_keeps_failure(self):
        from tests.test_task_ledger import ControllerIntegration
        harness = ControllerIntegration("test_conventional_requests_run_three_graphs_through_shared_coordinator")
        subtasks = [{"agent": "DESKTOP", "task": "primeira etapa", "params": {}, "original_task": "fazer"},
                    {"agent": "DESKTOP", "task": "segunda etapa", "params": {}, "original_task": "fazer",
                     "depends_on": 1}]
        settings = {"execution.model_budget_usd": 1.0, "execution.run_limit_s": 60,
                    "execution.model_replan": True, "execution.graph_patch": True}
        config = Mock(get=lambda key, default=None: settings.get(key, default), get_model=lambda role: "m")
        outcomes = iter([{"success": True}, {"success": False, "error": "janela sumiu"}])
        # Proposta de escopo novo (envio não pedido) chega pelo transporte e é recusada pelas políticas
        transport = lambda client, model, objective, state, agents: proposal(
            state["plan"], add=[{"agent": "DESKTOP", "task": "enviar a mensagem para o chefe", "requires": [1]}])
        with patch("core.objective_replanner.propose_graph_patch", side_effect=transport),                 patch("core.egress.offline", return_value=False):
            c = harness.run_task([], self.ledger, subtasks=subtasks, config=config,
                                 steps=[{"action": "wait", "params": {"seconds": 0}, "description": "passo"}],
                                 execute_step=lambda a, p: next(outcomes))
        task_id = self.ledger.task_ids()[0]
        kinds = [e.get("kind") for e in self.ledger.events(task_id) if e.get("type") == "note"]
        self.assertIn("graph_patch_rejected", kinds)
        self.assertNotIn("graph_recovered", kinds)
        self.assertEqual(self.ledger.load(task_id)["state"], "failed")
        self.assertEqual(c.engine.execute.call_count, 2)

    def test_graph_patch_is_off_by_default(self):
        from tests.test_task_ledger import ControllerIntegration
        harness = ControllerIntegration("test_conventional_requests_run_three_graphs_through_shared_coordinator")
        outcomes = iter([{"success": False, "error": "x"}])
        with patch("core.objective_replanner.propose_graph_patch") as transport:
            harness.run_task([], self.ledger, steps=[{"action": "wait", "params": {"seconds": 0},
                                                       "description": "passo"}],
                             execute_step=lambda a, p: next(outcomes))
        transport.assert_not_called()

if __name__ == "__main__":
    unittest.main()
