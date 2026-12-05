"""Recuperação compartilhada com Store real, escopo, contradição e payload do Chat."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from core.brain import Brain
from core.knowledge_context import retrieve_knowledge
from core.memory_types import access_scope
from core.session import Session
from tests.test_chat_agent import FakeClient, config, reply, text


class KnowledgeContextTests(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        (self.root / 'base/Conhecimento').mkdir(parents=True)
        self.brain = Brain(str(self.root / 'base'), str(self.root / 'personal'))
        self.addCleanup(self.brain.store.close)

    def note(self, name, body, **metadata):
        front = '\n'.join(f'{key}: {value}' for key, value in metadata.items())
        path = self.root / 'base/Conhecimento' / (name + '.md')
        path.write_text('---\n' + front + '\n---\n' + body, encoding='utf-8')
        return 'Conhecimento/' + name + '.md'

    def test_eligible_goal_evidence_has_provenance_and_deduplicates(self):
        body = 'O orçamento aprovado do projeto Nexo é R$9600.'
        rel = self.note('Nexo orçamento', body)
        self.note('Nexo duplicado', body)
        self.note('Bolo', 'Receita de bolo: três ovos.')
        packet = retrieve_knowledge(self.brain.store, 'Qual o orçamento do projeto Nexo?', agent='CHAT')
        self.assertEqual(len(packet.evidence), 1)
        self.assertEqual(packet.mode, 'fallback_lexical')
        self.assertIn('9600', packet.render())
        self.assertEqual(len(packet.evidence[0]['sha256']), 64)
        self.assertEqual(len(packet.render(1)), 0)
        self.assertLessEqual(len(packet.render(400).encode('utf-8')), 400)

    def test_conflicts_abstain_instead_of_picking_claimed_newest(self):
        self.note('Nexo A', 'Orçamento Nexo aprovado: 9600.', fact_key='nexo.budget', fact_value='9600')
        self.note('Nexo B', 'Orçamento Nexo aprovado: 15000.', fact_key='nexo.budget', fact_value='15000', updated_at='2099-01-01')
        packet = self.brain.knowledge_packet('CHAT', 'orçamento Nexo')
        self.assertEqual(packet.evidence, ())
        self.assertEqual(packet.conflicts, ('nexo.budget',))
        self.assertNotIn('15000', packet.render())

    def test_expiry_agent_filter_and_private_receipts_apply_before_limit(self):
        own = self.note('Nexo válido', 'Orçamento Nexo aprovado: 9600.', agente='CHAT')
        self.note('Nexo vencido', 'Orçamento Nexo aprovado: 11111.', valid_until='2000-01-01')
        self.note('Nexo outro agente', 'Orçamento Nexo aprovado: 22222.', agente='CODE')
        with access_scope('B'):
            self.brain.store.write('10 Agentes/Chat/Privada.md', '---\nmemory_kind: usuario\nsession_id: B\n---\nOrçamento Nexo 33333.')
            self.assertIn('33333', self.brain.store.read_memory('10 Agentes/Chat/Privada.md'))
        with access_scope('A'):
            packet = self.brain.knowledge_packet('CHAT', 'orçamento Nexo')
        self.assertEqual([row['source'] for row in packet.evidence], [own])
        self.assertNotIn('33333', packet.render())

    def test_irrelevant_query_abstains_and_deleted_or_changed_notes_disappear(self):
        self.note('Nexo', 'O orçamento do Nexo é 9600.')
        self.assertEqual(self.brain.knowledge_packet('CHAT', 'previsão meteorológica Recife').evidence, ())
        with access_scope('A'):
            self.brain.store.write('10 Agentes/Chat/Pessoal.md', 'Orçamento Nexo aprovado: 4200.')
            self.assertIn('4200', self.brain.knowledge_packet('CHAT', 'orçamento Nexo').render())
            (self.root / 'personal/10 Agentes/Chat/Pessoal.md').write_text('Orçamento Nexo: 999999.', encoding='utf-8')
            self.assertNotIn('999999', self.brain.knowledge_packet('CHAT', 'orçamento Nexo').render())

    def test_actual_chat_receives_sources_and_mcp_uses_the_same_packet(self):
        self.note('Nexo orçamento', 'O orçamento aprovado do projeto Nexo é R$9600.', agente='CHAT')
        from agents.chat_agent import ChatAgent
        import mcp_server
        client = FakeClient(reply(text('O orçamento é R$9600.')))
        agent = ChatAgent(client=client, config=config(**{'chat.context_hybrid': True, 'chat.vault_context': True}))
        session = Session()
        with patch('core.brain.get_brain', return_value=self.brain), \
             patch('agents.chat_agent.app_context', return_value='fixture'), access_scope(session.id):
            agent.respond('Qual o orçamento do projeto Nexo?', session, allow_actions=False)
            with patch('mcp_server._brain', return_value=self.brain):
                packet = json.loads(mcp_server.call_tool('brain_context', {'query': 'orçamento Nexo', 'agent': 'CHAT'}))
        self.assertIn('9600', str(client.calls[0]['messages']))
        self.assertEqual(packet['sources'][0]['source'], 'Conhecimento/Nexo orçamento.md')

    def test_base_agent_and_maestro_contract_can_share_the_same_brain_packet(self):
        self.note('Nexo prazo', 'O prazo do projeto Nexo é 18 de março.')
        from agents.base_agent import brain_guide
        with patch('core.brain.get_brain', return_value=self.brain):
            guide = brain_guide('DATA', 'Qual o prazo do projeto Nexo?')
        self.assertIn('18 de março', guide)
        self.assertIn('sha256', guide)
