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

    def test_packet_is_discarded_if_batch_changes_after_search_before_return(self):
        self.note('Nexo', 'Orçamento Nexo aprovado: 9600.')
        # O índice é válido; só a conferência final do pacote detecta a troca posterior.
        with patch.object(self.brain.store, 'batch_intact', side_effect=[True, False]):
            packet = self.brain.knowledge_packet('CHAT', 'orçamento Nexo')
        self.assertEqual(packet.evidence, ())
        self.assertFalse(getattr(self.brain.store._batch, 'roots_checked', False))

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

    def test_function_words_are_not_subject_evidence(self):
        self.note('Regiao do Windows', 'Ajuste a região e o formato das datas nas configurações; faz mais sentido aqui.')
        rel = self.note('Vendas', 'O gráfico das vendas por região usa a planilha Vendas 2026.')
        packet = self.brain.knowledge_packet('CHAT', 'faz um gráfico das vendas por região')
        self.assertEqual([row['source'] for row in packet.evidence], [rel])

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

    def test_rsi_context_changes_real_retrieval_limits_only_inside_its_agent_scope(self):
        from core.rsi_components import evaluation_scope
        for index in range(3):
            self.note(f'Nexo {index}', f'Nexo orçamento aprovado: {9600 + index}.')
        baseline = retrieve_knowledge(self.brain.store, 'Nexo orçamento', agent='FILE')
        self.assertEqual(len(baseline.evidence), 3)
        mutation = {'schema_version': 1, 'category': 'context', 'agent': 'FILE', 'baseline': 'file-v1',
                    'hypothesis': 'Reduzir contexto mantendo as fontes mais relevantes.',
                    'strategy': 'focused', 'max_sources': 1, 'max_bytes': 900}
        with evaluation_scope(mutation):
            candidate = retrieve_knowledge(self.brain.store, 'Nexo orçamento', agent='FILE')
            self.assertEqual(len(candidate.evidence), 1)
            self.assertTrue(candidate.render())
            self.assertLessEqual(len(candidate.render(10000).encode('utf-8')), 900)
            other = retrieve_knowledge(self.brain.store, 'Nexo orçamento', agent='CODE')
            self.assertEqual(len(other.evidence), 3)
        restored = retrieve_knowledge(self.brain.store, 'Nexo orçamento', agent='FILE')
        self.assertEqual(restored, baseline)

    def test_rsi_progressive_stops_at_two_full_coverage_sources_and_compact_abstains_on_large_unit(self):
        from core.rsi_components import evaluation_scope
        for index in range(3):
            self.note(f'Nexo {index}', f'Nexo orçamento aprovado: {9600 + index}.')
        mutation = {'schema_version': 1, 'category': 'context', 'agent': 'FILE', 'baseline': 'file-v1',
                    'hypothesis': 'Limitar expansão quando as fontes já cobrem a consulta.',
                    'strategy': 'progressive', 'max_sources': 4, 'max_bytes': 3000}
        with evaluation_scope(mutation):
            candidate = retrieve_knowledge(self.brain.store, 'Nexo orçamento', agent='FILE')
            self.assertEqual(len(candidate.evidence), 2)
        for path in (self.root / 'base/Conhecimento').glob('*.md'):
            path.unlink()
        self.note('Nexo longo', 'Nexo orçamento ' + 'dado ' * 120)
        self.assertEqual(len(retrieve_knowledge(self.brain.store, 'Nexo orçamento', agent='FILE').evidence), 1)
        mutation.update(strategy='compact', max_sources=4, max_bytes=3000)
        with evaluation_scope(mutation):
            compact = retrieve_knowledge(self.brain.store, 'Nexo orçamento', agent='FILE')
        self.assertEqual(compact.evidence, ())

    def test_rsi_compact_does_not_hide_contradiction_from_an_oversized_excerpt(self):
        from core.rsi_components import evaluation_scope
        self.note('Nexo A', 'Nexo orçamento aprovado: 9600.', fact_key='nexo.budget', fact_value='9600')
        self.note('Nexo B', 'Nexo orçamento ' + 'dado ' * 120, fact_key='nexo.budget', fact_value='15000')
        mutation = {'schema_version': 1, 'category': 'context', 'agent': 'FILE', 'baseline': 'file-v1',
                    'hypothesis': 'Reduzir contexto sem apagar conflitos das fontes elegíveis.',
                    'strategy': 'compact', 'max_sources': 1, 'max_bytes': 900}
        with evaluation_scope(mutation):
            packet = retrieve_knowledge(self.brain.store, 'Nexo orçamento', agent='FILE')
        self.assertEqual(packet.evidence, ())
        self.assertEqual(packet.conflicts, ('nexo.budget',))


class FactoryRelevanceTests(unittest.TestCase):
    """Corpus rotulado (tests/fixtures/knowledge_relevance_ptbr.json) sobre o vault de fábrica, nunca o pessoal.
    Pisos medidos em 07/12/2026 com o ranker lexical: recall@4 10/12, topo correto 8/12, abstenção 3/6."""

    def test_labeled_corpus_floors_and_test_material_is_never_evidence(self):
        repo = Path(__file__).resolve().parents[2]
        corpus = json.loads((Path(__file__).parent / 'fixtures/knowledge_relevance_ptbr.json').read_text(encoding='utf-8'))
        brain = Brain(vault_path=str(repo / 'vault'))
        self.addCleanup(brain.store.close)
        self.assertIsNone(brain.store.personal)
        found = top = abstained = answerable = 0
        for case in corpus['casos']:
            got = [row['source'] for row in retrieve_knowledge(brain.store, case['consulta'], agent='CHAT').evidence]
            for source in got:
                text = (repo / 'vault' / source).read_text(encoding='utf-8')
                self.assertNotRegex(text[:400], r'(?m)^tipo:\s*(avaliacao|benchmark|roteiro-de-testes|template)\s*$')
            if case['aceitas']:
                answerable += 1
                found += any(source in case['aceitas'] for source in got)
                top += bool(got) and got[0] in case['aceitas']
            else:
                abstained += not got
        self.assertEqual((answerable, len(corpus['casos']) - answerable), (12, 6))
        self.assertGreaterEqual(found, 10)
        self.assertGreaterEqual(top, 8)
        self.assertGreaterEqual(abstained, 3)
