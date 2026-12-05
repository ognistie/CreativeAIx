"""G0/G1: recusas classificadas, matriz requisito -> nó -> evidência, TTFT, recursos e correlação de ids."""
import ast
from pathlib import Path
import sys
import time
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core import phase_timing  # noqa: E402
from core.goal import Goal  # noqa: E402
from core.run_telemetry import (classify_refusal, process_resources, refusal_summary,  # noqa: E402
                                requirement_matrix, summarize)

APP = Path(__file__).resolve().parents[1]


def _literals(module: str, function: str | None = None, call: str | None = None) -> list[str]:
    """Strings literais devolvidas (return '...') ou passadas a uma exceção de recusa no código real."""
    tree = ast.parse((APP / module).read_text(encoding="utf-8"))
    out = []
    for node in ast.walk(tree):
        if function and isinstance(node, ast.FunctionDef) and node.name == function:
            for sub in ast.walk(node):
                if isinstance(sub, ast.Return) and isinstance(sub.value, (ast.Constant, ast.JoinedStr)):
                    out.append(_text(sub.value))
        if call and isinstance(node, ast.Call) and getattr(node.func, "id", "") == call and node.args:
            if isinstance(node.args[0], (ast.Constant, ast.JoinedStr)):
                out.append(_text(node.args[0]))
    return [s for s in out if s]


def _text(node) -> str:
    if isinstance(node, ast.Constant):
        return node.value if isinstance(node.value, str) else ""
    return "".join(v.value if isinstance(v, ast.Constant) else "X" for v in node.values)


class RefusalTaxonomyTests(unittest.TestCase):
    def test_every_policy_refusal_in_code_has_a_category(self):
        sources = (_literals("core/action_policy.py", function="authorize")
                   + _literals("core/file_contracts.py", function="validate")
                   + _literals("core/gateway_conformance.py", call="GatewayRefused")
                   + _literals("core/lab_budget.py", call="RequestLimit")
                   + _literals("core/target_state.py", function="mismatch"))
        self.assertGreater(len(sources), 20)
        unknown = [s for s in sources if classify_refusal(s) == "outro"]
        self.assertEqual(unknown, [])

    def test_specific_categories(self):
        cases = {
            "Ferramenta open_app nao autorizada para CODE.": "ferramenta_nao_autorizada",
            "Modo offline: a ferramenta depende de aplicação externa sem isolamento de rede.": "offline",
            "Atalho bloqueado: abre Executar/Iniciar/terminal, onde digitar executa comandos.": "atalho_bloqueado",
            "Exclusao requer confirmacao explicita no pedido original.": "confirmacao",
            "Caminho fora do escopo do pedido: C:/x": "escopo",
            "Formato de documento não suportado pelo renderizador local.": "formato",
            "OpenRouter: sem preço declarado em providers.prices; o teto de custo não fecha.": "orcamento",
            "origem mudou": "alvo_mudou", "foco perdido": "alvo_mudou", "timeout": "tempo", "cancelado": "cancelado",
            "": "sem_motivo", "algo inédito": "outro",
        }
        for reason, kind in cases.items():
            self.assertEqual(classify_refusal(reason), kind, reason)
        self.assertEqual(refusal_summary(["timeout", "timeout", "foco perdido"]), {"alvo_mudou": 1, "tempo": 2})


class RequirementMatrixTests(unittest.TestCase):
    def test_multi_format_delivery_maps_each_format_to_nodes(self):
        goal = Goal.parse("Crie um relatório em PDF e DOCX sobre vendas")
        self.assertEqual(goal.intent, "deliver_artifact")
        evidence = [
            {"action": "create_document", "graph_node": "n1", "success": True, "evidence_level": 3,
             "artifacts": {"files": ["C:/out/r.pdf"]}},
            {"action": "create_document", "graph_node": "n2", "success": False, "evidence_level": 0,
             "artifacts": {"files": ["C:/out/r.docx"]}},
            {"action": "wait", "graph_node": "n3", "success": True},
        ]
        rows = {r["requisito"]: r for r in requirement_matrix(goal, evidence)}
        self.assertEqual(rows["formato:pdf"], {"requisito": "formato:pdf", "nos": ["n1"],
                                               "evidencia": "verificado", "situacao": "atendido"})
        self.assertEqual(rows["formato:docx"]["situacao"], "sem evidência")
        self.assertEqual(rows["formato:docx"]["nos"], ["n2"])
        self.assertEqual(rows["correct_format"]["situacao"], "atendido")

    def test_open_goal_has_no_requirements_and_summary_counts_refusals(self):
        class Run:
            contract = Goal.parse("abre o bloco de notas")
            evidence = [{"action": "hotkey", "status": "rejected", "error": "Atalho bloqueado: abre Executar."},
                        {"action": "click", "status": "needs_confirmation", "reason": "preciso da sua confirmação"}]
        out = summarize(Run())
        self.assertNotIn("requisitos", out)
        self.assertEqual(out["recusas"], {"atalho_bloqueado": 1, "confirmacao": 1})


class TimingAndResourcesTests(unittest.TestCase):
    def test_ttft_marker_records_first_text_only(self):
        clock = phase_timing.PhaseClock()
        with phase_timing.scope(clock):
            mark = phase_timing.first_text_marker()
            time.sleep(0.01)
            mark()
            mark()
            other = phase_timing.first_text_marker()
            other()
        self.assertEqual(len(clock.ttft_ms), 2)
        self.assertGreaterEqual(clock.ttft_ms[0], 9)
        snap = clock.snapshot()
        self.assertEqual(snap["ttft_ms"], clock.ttft_ms)
        self.assertIn("cpu_ms", snap["recursos"])
        self.assertIn("processo inteiro", snap["recursos"]["escopo"])

    def test_marker_outside_run_is_noop(self):
        phase_timing.first_text_marker()()             # sem relógio: nada quebra, nada é gravado

    def test_process_resources(self):
        res = process_resources()
        self.assertGreaterEqual(res["cpu_ms"], 0)
        self.assertGreater(res.get("rss_mb", 1), 0)


class CorrelationTests(unittest.TestCase):
    def test_activity_events_carry_ledger_task_id(self):
        from core.panorama import ActivityTrace
        seen = []
        trace = ActivityTrace(7, seen.append)
        trace.record("planning", status="started")
        trace.task_id = "20261204_120000_abcd"
        trace.record("execution", status="completed")
        self.assertEqual([e["task_id"] for e in seen], ["", "20261204_120000_abcd"])
        self.assertTrue(all(e["run_id"] == 7 for e in seen))


if __name__ == "__main__":
    unittest.main()
