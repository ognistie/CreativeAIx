"""Qualidade do que o vault de fábrica põe no prompt (nunca a camada pessoal).

Trava a revisão do Segundo Cérebro de 07/12/2026: nenhuma afirmação desmentida pelo código atual, skill só quando o
pedido toca no assunto, regra nunca cortada no meio, nota já usada não volta como conhecimento citado, e o que o
agente precisa para decidir está no contexto.
"""
import re
import unittest
from pathlib import Path
from unittest.mock import patch

REPO = Path(__file__).resolve().parents[2]

# Afirmações que o código atual desmente (Data/File não geram script; não há ZIP nem hash; espera é por janela).
OBSOLETE = (r"Script openpyxl", r"os\.scandir", r"Autorizacao universal", r"File Agent \(zip\)",
            r"Sempre `wait` 3", r"hash s[oó] nos candidatos")
EVERYDAY = [("DESKTOP", "aumenta o volume do computador"), ("DESKTOP", "abre as configurações de bluetooth"),
            ("DESKTOP", "escreve no bloco de notas uma lista de compras"), ("WEB", "abra o youtube e procure aula de python"),
            ("FILE", "organize a pasta Downloads por tipo"), ("DATA", "converte esse csv em excel com filtro"),
            ("MAESTRO", "me dá ideias de como usar o gmail no trabalho"), ("MAESTRO", "abre o spotify e toca minha playlist")]
NEEDED = {("MAESTRO", "me dá ideias de como usar o gmail no trabalho"): r"responda direto",
          ("FILE", "faça backup da pasta Documentos em um zip"): r"(?i)zip.{0,60}n[aã]o t[eê]m ferramenta",
          ("FILE", "encontre arquivos duplicados na pasta Fotos"): r"(?i)nome igual n[aã]o prova",
          ("DESKTOP", "abre as configurações de bluetooth"): r"ms-settings:bluetooth",
          ("DATA", "cria uma planilha de orçamento mensal com totais por categoria"): r"SUMIF",
          ("WEB", "compare o preço da geladeira em duas lojas"): r"(?i)pelo menos 2 resultados"}


class FactoryVaultContext(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import core.brain as brain_module
        import core.lexicon as lexicon
        from core.brain import Brain
        cls.brain = Brain(vault_path=str(REPO / "vault"))
        assert cls.brain.store.personal is None
        cls.patch = patch.object(brain_module, "get_brain", return_value=cls.brain)
        cls.patch.start()
        cls.lexicon = lexicon
        lexicon._instance = None

    @classmethod
    def tearDownClass(cls):
        cls.patch.stop()
        cls.lexicon._instance = None
        cls.brain.store.close()

    def packet(self, agent, task):
        return self.brain.context_packet(agent, task)

    def test_no_claim_contradicted_by_current_code_reaches_the_prompt(self):
        for agent, task in EVERYDAY + list(NEEDED):
            text = self.packet(agent, task).render()
            for pattern in OBSOLETE:
                with self.subTest(task=task, pattern=pattern):
                    self.assertNotRegex(text, pattern)

    def test_engineering_skills_do_not_ride_along_on_everyday_requests(self):
        from core.skills import SkillBook
        book = SkillBook(self.brain)
        for agent, task in EVERYDAY:
            with self.subTest(task=task):
                self.assertEqual([s.name for s in book.pick(agent, task)], [])

    def test_agent_rules_are_cut_only_at_whole_lines(self):
        from core.brain import AGENT_FOLDERS
        for agent in AGENT_FOLDERS:
            text = self.brain.agent_notes(agent)
            with self.subTest(agent=agent):
                self.assertTrue(text)
                for line in text.splitlines():
                    self.assertNotRegex(line, r"[+,(—-]\s*$")

    def test_note_already_in_context_is_not_cited_again_as_knowledge(self):
        for agent, task in (("FILE", "encontre arquivos duplicados na pasta Fotos"),
                            ("MAESTRO", "me dá ideias de como usar o gmail no trabalho")):
            own = {"FILE": "10 Agentes/File/File Agent.md", "MAESTRO": "00 Maestro/Maestro.md"}[agent]
            with self.subTest(task=task):
                self.assertNotIn(own, self.packet(agent, task).sources)

    def test_what_the_agent_needs_to_decide_is_in_the_context(self):
        for (agent, task), pattern in NEEDED.items():
            with self.subTest(task=task):
                self.assertRegex(self.packet(agent, task).render(), pattern)

    def test_engineering_history_is_kept_but_never_injected(self):
        history = REPO / "vault" / "90 Sistema" / "Historico de engenharia.md"
        self.assertIn("[!note] Sucesso não é tentativa", history.read_text(encoding="utf-8"))
        lessons = self.brain.find_lessons("cancelar a tarefa e o circuit-breaker da pesquisa", k=5)
        self.assertNotIn("Sucesso não é tentativa", [row["title"] for row in lessons])
        from core.knowledge_context import retrieve_knowledge
        cited = retrieve_knowledge(self.brain.store, "circuit-breaker contava sucessos", agent="CHAT")
        self.assertNotIn("90 Sistema/Historico de engenharia.md", [row["source"] for row in cited.evidence])

    def test_cited_excerpt_is_the_matching_row_not_the_note_header(self):
        from core.knowledge_context import _excerpt
        note = ("# Dicionário\n\nTexto de abertura sem relação.\n\n| Fala | Ação |\n|---|---|\n"
                "| aumenta o som | volume |\n| bluetooth / fone | ms-settings:bluetooth |\n")
        excerpt = _excerpt(note, "conectar fone bluetooth")
        self.assertIn("ms-settings:bluetooth", excerpt)
        self.assertIn("| Fala | Ação |", excerpt)
        self.assertNotIn("abertura", excerpt)
        self.assertNotIn("aumenta o som", excerpt)
        self.assertEqual(_excerpt(note, "receita de bolo"), "")


if __name__ == "__main__":
    unittest.main()
