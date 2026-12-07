"""Incidente: a pessoa pediu ideias de uso do Gmail, respondeu à pergunta de esclarecimento e o assistente perguntou
de novo, várias vezes. O defeito não era do Gmail: qualquer pedido que já trouxesse a resposta podia voltar à mesma
pergunta, por três caminhos que este arquivo cobre com assuntos diferentes.

1. A heurística determinística do Maestro olhava o pedido ORIGINAL (anexado à resposta) e repetia a pergunta.
2. O planejador podia pedir esclarecimento outra vez sem limite, inclusive a mesma pergunta.
3. O resolvedor, com uma pergunta pendente, podia trocar a resposta da pessoa por outra pergunta.
"""
import json
import unittest
from unittest.mock import patch

from agents.maestro import MAX_CLARIFY_ROUNDS, Maestro, _detect_ambiguity
from core.followup import answered_rounds, original_request, resolve, with_answer
from core.session import Session

PLAN = {"analysis": "Mandar a mensagem (premissa: WhatsApp do João)", "subtasks": [
    {"agent": "DESKTOP", "task": "mandar 'oi' ao João no WhatsApp", "params": {"app": "whatsapp"}}]}


def maestro(answers):
    """Maestro sem rede: _ask devolve as respostas em sequência e registra as dicas recebidas."""
    m = Maestro.__new__(Maestro)
    m._memory, m.model, m.effort = None, "fake", "low"
    m.hints = []
    queue = list(answers)

    def ask(task, hint="", feedback=""):
        m.hints.append(hint)
        return dict(queue.pop(0))
    m._ask = ask
    return m


def clarification(question, why=""):
    return {"needs_clarification": True, "question": question, "why": why or "falta um dado", "subtasks": []}


class AnsweredRequestIsNotReaskedByTheHeuristic(unittest.TestCase):
    CASES = [("envia pra ele", "pro João, pelo WhatsApp, dizendo que vou atrasar"),
             ("atualiza o relatorio do mes passado", "o de vendas, novembro de 2026"),
             ("conserta", "o botão de salvar do site que você criou")]

    def test_vague_original_is_ambiguous_but_its_answered_version_reaches_the_planner(self):
        for original, answer in self.CASES:
            with self.subTest(original=original):
                first = _detect_ambiguity(original)
                self.assertIsNotNone(first)
                task = with_answer(original, first["question"], answer)
                self.assertEqual((answered_rounds(task), original_request(task)), (1, original))
                m = maestro([PLAN])
                with patch("agents.maestro.shortcut_open_plan", return_value=None), \
                        patch("core.plan_validator.validate_plan") as check:
                    check.return_value.approved, check.return_value.violations = True, []
                    plan = m.analyze(task)
                self.assertFalse(plan.get("needs_clarification"), plan)
                self.assertEqual(plan["subtasks"], PLAN["subtasks"])


class PlannerDoesNotLoopOnClarifications(unittest.TestCase):
    TASK = with_answer("me dá ideias de como usar o gmail", "Para qual finalidade?", "no trabalho, para não perder prazos")

    def analyze(self, answers, task=None):
        m = maestro(answers)
        with patch("agents.maestro.shortcut_open_plan", return_value=None), \
                patch("core.plan_validator.validate_plan") as check:
            check.return_value.approved, check.return_value.violations = True, []
            return m, m.analyze(task or self.TASK)

    def test_after_an_answer_the_planner_is_told_to_proceed_with_stated_assumptions(self):
        m, plan = self.analyze([clarification("Para qual finalidade?"), PLAN])
        self.assertEqual(plan["subtasks"], PLAN["subtasks"])
        self.assertIn("JÁ RESPONDEU", m.hints[-1])

    def test_the_same_question_is_never_asked_twice(self):
        m, plan = self.analyze([clarification("Para qual finalidade?"), clarification("para qual finalidade")])
        self.assertTrue(plan.get("limitation"), plan)
        self.assertFalse(plan.get("needs_clarification"))
        self.assertIn("pedido completo", plan["message"])

    def test_a_new_indispensable_question_is_allowed_once_then_it_stops(self):
        _, plan = self.analyze([clarification("Para qual finalidade?"), clarification("Qual conta do Gmail?")])
        self.assertTrue(plan.get("needs_clarification"), plan)
        task = with_answer(self.TASK, "Qual conta do Gmail?", "a do trabalho")
        self.assertEqual(answered_rounds(task), MAX_CLARIFY_ROUNDS)
        _, plan = self.analyze([clarification("Qual o seu cargo?"), clarification("Qual o seu cargo?")], task)
        self.assertTrue(plan.get("limitation"), plan)

    def test_unanswered_request_still_gets_its_one_question(self):
        _, plan = self.analyze([clarification("Qual arquivo?")], task="atualiza a planilha de custos")
        self.assertTrue(plan.get("needs_clarification"))


class ResolverKeepsTheAnswer(unittest.TestCase):
    def session(self, task, question):
        s = Session()
        s.add_turn("oi", "oi", "question")
        s.set_pending(question, task)
        return s

    def test_model_asking_again_while_a_question_waits_continues_the_request(self):
        cases = [("me dá ideias de como usar o gmail", "Para qual finalidade?",
                  "acho que seria bom ter algo que me ajude a não esquecer prazos importantes"),
                 ("monta um roteiro de viagem", "Para onde e quantos dias?",
                  "estava pensando em algum lugar de praia tranquilo, uma semana mais ou menos")]
        for task, question, said in cases:
            with self.subTest(task=task):
                s = self.session(task, question)
                llm = lambda system, user: json.dumps({"kind": "clarify", "question": "Pode detalhar melhor?"})
                res = resolve(said, s, llm=llm)
                self.assertEqual((res["kind"], res["via"]), ("new", "pending"))
                self.assertEqual(original_request(res["task"]), task)
                self.assertIn(said, res["task"])
                self.assertIsNone(s.pending)

    def test_clarify_without_a_waiting_question_is_still_possible(self):
        s = Session()
        s.add_turn("cria um site", "cria um site", "new", ["CODE"], True)
        s.code = {"folder": "C:/site", "files": ["index.html"]}
        llm = lambda system, user: json.dumps({"kind": "clarify", "question": "O que você quer trocar?"})
        res = resolve("troque algumas coisas", s, llm=llm)
        self.assertEqual(res["kind"], "clarify")


if __name__ == "__main__":
    unittest.main()
