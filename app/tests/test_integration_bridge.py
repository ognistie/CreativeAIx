"""A interface só delega a capacidades concedidas pelo host, em arquivos sintéticos."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock, patch

from desktop.integration_bridge import IntegrationBridge
from core.session import Session
from core import file_egress


class IntegrationBridgeTests(TestCase):
    def setUp(self):
        self.bridge = IntegrationBridge()
        self.session = Session()
        self.bridge._controller = SimpleNamespace(session=self.session, _config=Mock(get_model=lambda _: 'claude-haiku-5-5'))
        self.addCleanup(file_egress.revoke, self.session)

    def test_register_requires_explicit_permissions_and_source_approval(self):
        manager = Mock()
        with patch('core.mcp_client.get_mcp_clients', return_value=manager):
            response = json.loads(self.bridge.mcpClientRegister('{"id":"fixture","script":"x.py","approved":true}'))
            self.assertFalse(response['ok'])
            manager.register.assert_not_called()
            manager.register.return_value = []
            response = json.loads(self.bridge.mcpClientRegister(json.dumps({'id': 'fixture', 'script': 'x.py',
                'approved': True, 'permissions': [{'name': 'read', 'read_only': True, 'resources': {'path': ['C:\\fixture']}}]})))
            self.assertTrue(response['ok'])
            self.assertTrue(manager.register.call_args.kwargs['approved'])
            self.assertTrue(manager.register.call_args.kwargs['permissions'][0].read_only)

    def test_file_grant_requires_file_in_conversation_and_can_be_revoked(self):
        with TemporaryDirectory(prefix='bridge-egress-', dir=Path.cwd()) as temp:
            path = Path(temp) / 'sample.txt'
            path.write_text('dados sintéticos', encoding='utf-8')
            response = json.loads(self.bridge.fileEgressSet(str(path), True))
            self.assertFalse(response['ok'])
            self.session.remember_files([str(path)])
            with file_egress.scope(self.session):
                file_egress.track(str(path))
            response = json.loads(self.bridge.fileEgressSet(str(path), True))
            self.assertTrue(response['ok'])
            self.assertTrue(response['files'][0]['authorized'])
            self.assertTrue(json.loads(self.bridge.fileEgressRevokeAll())['ok'])
            self.assertFalse(json.loads(self.bridge.fileEgressStatus())['files'][0]['authorized'])
