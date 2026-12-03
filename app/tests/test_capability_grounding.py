"""Consciência de capacidades (Entrega B): falsa incapacidade do modelo é confrontada com o inventário real.

Transporte simulado. "Não tenho acesso aos seus arquivos", com as ferramentas de leitura oferecidas e não usadas,
faz o Chat descartar esse texto (on_reset) e mostrar ao modelo as ferramentas que ele TEM, uma única vez. Quando a
leitura foi tentada e falhou, a limitação verdadeira é mantida.
"""
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from agents.chat_agent import ChatAgent

CLAIM = "Infelizmente não tenho acesso aos seus arquivos. Mas posso te passar um roteiro de análise."


def text(t):
    return SimpleNamespace(type="text", text=t)


def tool(name, args, id_="t1"):
    return SimpleNamespace(type="tool_use", id=id_, name=name, input=args)


class Grounding(unittest.TestCase):
    def agent(self, *replies):
        seen = []
        replies = list(replies)

        def converse(model, system, messages, tools, on_text=None, **kw):
            seen.append({"messages": [dict(m) for m in messages], "tools": [t["name"] for t in tools]})
            reply = replies.pop(0)
            for block in reply.content:
                if block.type == "text" and on_text:
                    on_text(block.text)
            return reply
        cfg = Mock(get=lambda k, d=None: {"chat.web_search": False}.get(k, d), get_model=lambda n: "m",
                   get_effort=lambda n: None)
        agent = ChatAgent(client=Mock(converse=converse), config=cfg)
        agent.system_prompt = lambda: "S"
        return agent, seen

    def test_false_incapacity_is_replaced_by_real_reading(self):
        agent, seen = self.agent(
            SimpleNamespace(content=[text(CLAIM)], stop_reason="end_turn"),
            SimpleNamespace(content=[tool("listar_pasta", {"caminho": "C:/proj"})], stop_reason="tool_use"),
            SimpleNamespace(content=[text("A pasta tem main.py e agents/.")], stop_reason="end_turn"))
        resets = []
        agent.run_tool = lambda name, args, scope: "main.py\nagents/"
        result = agent.respond("analise a pasta C:/proj", None, on_reset=resets.append)
        self.assertEqual(result.text, "A pasta tem main.py e agents/.")
        self.assertNotIn("não tenho acesso", result.text.lower())
        self.assertEqual(resets, [""])                                   # o texto falso some da tela
        correction = seen[1]["messages"][-1]["content"]
        self.assertIn("correcao_do_app", correction)
        self.assertIn("listar_pasta", correction)
        self.assertEqual(result.tools_used, ["listar_pasta"])

    def test_correction_happens_once(self):
        agent, seen = self.agent(
            SimpleNamespace(content=[text(CLAIM)], stop_reason="end_turn"),
            SimpleNamespace(content=[text(CLAIM)], stop_reason="end_turn"))
        result = agent.respond("analise a pasta C:/proj", None)
        self.assertEqual(len(seen), 2)
        self.assertIn("não tenho acesso", result.text.lower())               # não insiste para sempre

    def test_true_limitation_after_failed_read_is_kept(self):
        agent, seen = self.agent(
            SimpleNamespace(content=[tool("ler_arquivo", {"caminho": "C:/x/segredo.txt"})], stop_reason="tool_use"),
            SimpleNamespace(content=[text("Não consigo acessar o arquivo: a pasta não foi liberada.")], stop_reason="end_turn"))
        from core.chat_tools import ToolError

        def refuse(name, args, scope):
            raise ToolError("pasta fora do escopo da conversa")
        agent.run_tool = refuse
        result = agent.respond("leia C:/x/segredo.txt", None)
        self.assertEqual(len(seen), 2)
        self.assertIn("não foi liberada", result.text)

    def test_normal_answers_are_untouched(self):
        agent, seen = self.agent(SimpleNamespace(content=[text("RAG é recuperar contexto antes de gerar.")],
                                                 stop_reason="end_turn"))
        result = agent.respond("o que é RAG?", None)
        self.assertEqual(len(seen), 1)
        self.assertEqual(result.text, "RAG é recuperar contexto antes de gerar.")

    def test_internet_limitation_is_not_a_file_capability_claim(self):
        agent, seen = self.agent(SimpleNamespace(content=[text("Não tenho acesso à internet agora.")],
                                                 stop_reason="end_turn"))
        agent.respond("qual a cotação do dólar?", None)
        self.assertEqual(len(seen), 1)


if __name__ == "__main__":
    unittest.main()
