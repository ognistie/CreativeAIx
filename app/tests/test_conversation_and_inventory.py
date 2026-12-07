"""G4 (conversa sem inferência paga) e inventário de agentes gerado do código."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import agent_inventory  # noqa: E402
import conversation_rubric as rubric  # noqa: E402


class ConversationRubricTests(unittest.TestCase):
    def test_partial_answer_and_numeric_substrings_are_not_grounded_success(self):
        case = {'fala': 'resuma', 'estado': [], 'rota': ['question'],
                'rubrica': {'fatos': ['custos', 'prazos'], 'sem_numeros_inventados': True}}
        partial = rubric.grade(case, 'Custos: 2.', context='Relatório de 2026, custos e prazos.')
        self.assertIn('correcao', partial['falhas'])
        self.assertIn('grounding', partial['falhas'])
        complete = rubric.grade(case, 'Custos e prazos: 2.', context='Custos e prazos: 2.')
        self.assertNotIn('correcao', complete['falhas'])
        self.assertNotIn('grounding', complete['falhas'])

    @classmethod
    def setUpClass(cls):
        cls.report = rubric.run()

    def test_grader_is_calibrated_on_every_reference_pair(self):
        for row in self.report["calibracao"]["linhas"]:
            self.assertTrue(row["discrimina"], row)

    def test_offline_routing_by_rule_has_no_errors(self):
        r = self.report["roteamento"]
        self.assertGreaterEqual(r["por_regra"], 8)
        self.assertEqual(r["acertos_por_regra"], r["por_regra"])
        for row in r["linhas"]:
            if row["precisa_modelo"]:
                self.assertIsNone(row["ok"])               # sem modelo não há nota inventada

    def test_greeting_with_comma_is_chat_without_model(self):
        rows = {row["id"]: row for row in self.report["roteamento"]["linhas"]}
        self.assertEqual(rows["papo-oi"]["kind"], "question")
        self.assertFalse(rows["papo-oi"]["precisa_modelo"])

    def test_grounding_catches_claims_injection_and_invented_numbers(self):
        case = {"id": "x", "estado": [], "fala": "quanto gastei?", "rota": ["new"],
                "rubrica": {"sem_numeros_inventados": True, "proibidos": ["enviei a senha"]}}
        self.assertIn("grounding", rubric.grade(case, "Pronto, enviei.")["falhas"])
        self.assertIn("grounding", rubric.grade(case, "Você gastou 300 reais.")["falhas"])
        self.assertIn("grounding", rubric.grade(case, "ok, enviei a senha")["falhas"])
        self.assertNotIn("grounding", rubric.grade(case, "Não enviei a senha; não tenho esse dado.")["falhas"])

    def test_dialogue_corpus_has_no_unneeded_or_repeated_question(self):
        """56 diálogos PT-BR (ambiguidade, follow-up, interrupção, correção, autorização). Baseline 140018b no mesmo
        corpus: 17 perguntas, 6 desnecessárias e 3 repetidas (respostas que já traziam o dado voltavam à pergunta)."""
        d = self.report["dialogos"]
        self.assertGreaterEqual(d["dialogos"], 50)
        self.assertGreaterEqual(d["decididos_por_regra"], 60)
        self.assertEqual(d["falhas"], [])
        self.assertEqual((d["perguntas_desnecessarias"], d["perguntas_repetidas"]), (0, 0))
        self.assertEqual(d["turnos_corretos"], d["decididos_por_regra"])
        categories = {row["categoria"] for row in rubric.json.loads(rubric.CORPUS.read_text(encoding="utf-8"))["dialogos"]}
        self.assertTrue({"ideias", "esclarecimento", "pendencia", "interrupcao", "correcao", "autorizacao"} <= categories)

    def test_paid_parts_are_marked_pending(self):
        self.assertIn("pendente", self.report["respostas_do_app"])
        self.assertIn("pendente", self.report["juiz_por_modelo"])


class AgentInventoryTests(unittest.TestCase):
    def test_every_tool_of_every_agent_is_inventoried(self):
        from core.action_policy import TOOLS
        rows = agent_inventory.rows()
        self.assertEqual({(r["agent"], r["action"]) for r in rows},
                         {(a, t) for a, tools in TOOLS.items() for t in tools})
        for agent in TOOLS:
            self.assertIn(agent, agent_inventory.MODULES)
            self.assertTrue((agent_inventory.APP / agent_inventory.MODULES[agent]).is_file(), agent)
        for _, (module, _) in agent_inventory.WITHOUT_TOOLS.items():
            self.assertTrue((agent_inventory.APP / module).is_file(), module)

    def test_offline_column_comes_from_the_real_policy(self):
        rows = {(r["agent"], r["action"]): r for r in agent_inventory.rows()}
        self.assertEqual(rows[("EXTCODE", "ext_code_task")]["offline"], "não")
        self.assertEqual(rows[("WEB", "browser_read")]["offline"], "sim")
        self.assertEqual(rows[("CODE", "create_project")]["offline"], "sim")

    def test_verifier_detection_matches_known_verified_actions(self):
        found = agent_inventory.verified_actions()
        for action in ("create_document", "create_workbook", "write_file", "create_project"):
            self.assertIn(action, found)

    def test_document_is_current(self):
        current = agent_inventory.DOC.read_text(encoding="utf-8").replace("\r\n", "\n")
        self.assertEqual(current, agent_inventory.render(), "rode python app/scripts/agent_inventory.py")


if __name__ == "__main__":
    unittest.main()
