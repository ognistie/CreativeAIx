"""Fronteira real do Chat: elegibilidade antes de contexto e concessão de caminhos."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from agents.chat_agent import ChatAgent, history_messages
from core.context_engine import session_turns
from core.file_contracts import conversation_roots
from core.memory_types import access_scope
from core.session import Session, Turn
from tests.test_chat_agent import FakeClient, config, reply, text


class CognitiveContextBoundaryTests(unittest.TestCase):
    def session(self):
        session = Session()
        session.turns = [
            Turn('ALLOW_OWN', '', 'question', reply='próprio', session_id=session.id),
            Turn('CANARY_FOREIGN_CONTEXT', '', 'question', reply='de outra conversa', session_id='foreign'),
            Turn('CANARY_EXPIRED_CONTEXT', '', 'question', reply='antigo', session_id=session.id, valid_until='2000-01-01'),
            Turn('CANARY_SUPERSEDED_CONTEXT', '', 'question', reply='substituído', session_id=session.id, superseded_by='new')]
        return session

    def test_actual_respond_filters_before_both_history_and_hybrid_recall(self):
        for hybrid in (False, True):
            session = self.session()
            original = session.to_dict()
            client = FakeClient(reply(text('Resposta de controle.')))
            agent = ChatAgent(client=client, config=config(**{'chat.context_hybrid': hybrid}))
            with patch.object(agent, 'system_prompt', return_value='fixture'), \
                 patch('agents.chat_agent.app_context', return_value='fixture'), access_scope(session.id):
                agent.respond('Qual foi o contexto?', session, allow_actions=False)
            payload = str(client.calls)
            self.assertIn('ALLOW_OWN', payload)
            for canary in ('CANARY_FOREIGN_CONTEXT', 'CANARY_EXPIRED_CONTEXT', 'CANARY_SUPERSEDED_CONTEXT'):
                self.assertNotIn(canary, payload)
            self.assertEqual(session.to_dict()['turns'], original['turns'])

    def test_wrong_host_scope_cannot_grant_files_or_context_from_session(self):
        with TemporaryDirectory() as temporary:
            folder = Path(temporary)
            session = self.session()
            session.files = [str(folder / 'private.txt')]
            session.folder = str(folder)
            session.turns[0].said = f'Leia o arquivo "{folder / "private.txt"}"'
            for active in (None, 'other'):
                with access_scope(active):
                    self.assertEqual(session_turns(session), [])
                    self.assertEqual(conversation_roots(session), [])

    def test_history_masks_secrets_without_rewriting_storage(self):
        session = self.session()
        canary = 'sk-' + 'x' * 24
        session.turns[0].said = canary
        result = history_messages(session.turns)
        self.assertNotIn(canary, str(result))
        self.assertEqual(session.turns[0].said, canary)
