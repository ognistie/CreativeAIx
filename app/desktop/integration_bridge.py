"""Controles explícitos de integrações e transmissão; nenhuma entrada vem de modelo."""
import json
from desktop.typed_rsi_bridge import TypedRsiBridge


def _json(value):
    return json.dumps(value, ensure_ascii=False)


class IntegrationBridge(TypedRsiBridge):
    @staticmethod
    def _integration_call(operation):
        from core.mcp_client import McpError
        from core.egress import EgressDenied
        from core.chat_tools import ToolError
        try:
            return _json({'ok': True, **operation()})
        except (McpError, EgressDenied, ToolError, ValueError, TypeError, KeyError, OSError) as error:
            # Não mostrar respostas externas, argumentos ou credenciais em erros de transporte.
            from core.chat_tools import mask_secrets
            detail = mask_secrets(str(error))[:240] if isinstance(error, (McpError, EgressDenied)) else type(error).__name__
            return _json({'ok': False, 'error': detail})

    def mcpClients(self) -> str:
        from core.mcp_client import get_mcp_clients
        return self._integration_call(lambda: {'servers': get_mcp_clients().list_servers()})

    def mcpConnectionTemplates(self) -> str:
        from core.coding_agents import mcp_connection_templates
        return self._integration_call(mcp_connection_templates)

    def mcpClientRegister(self, payload: str) -> str:
        def register():
            from core.mcp_client import get_mcp_clients, ToolPermission
            data = json.loads(payload)
            fields = {'id', 'script', 'approved', 'permissions', 'timeout', 'max_calls', 'expires_in'}
            if not isinstance(data, dict) or set(data) - fields or len(payload) > 32000:
                raise ValueError('Cadastro inválido.')
            rows = data.get('permissions', [])
            if not isinstance(rows, list) or not 1 <= len(rows) <= 100:
                raise ValueError('Declare as ferramentas permitidas.')
            permissions = []
            for row in rows:
                if not isinstance(row, dict) or set(row) - {'name', 'read_only', 'resources'}:
                    raise ValueError('Permissão inválida.')
                if type(row.get('read_only', True)) is not bool:
                    raise ValueError('Permissão deve declarar leitura ou escrita.')
                resources = row.get('resources', {})
                if not isinstance(resources, dict) or any(not isinstance(v, list) or not all(isinstance(p, str) for p in v)
                                                          for v in resources.values()):
                    raise ValueError('Escopos inválidos.')
                permissions.append(ToolPermission(row['name'], read_only=row.get('read_only', True),
                                                  resources={k: tuple(v) for k, v in resources.items()}))
            servers = get_mcp_clients().register(data['id'], data['script'], approved=data.get('approved') is True,
                permissions=tuple(permissions), timeout=data.get('timeout', 5), max_calls=data.get('max_calls', 100),
                expires_in=data.get('expires_in', 3600))
            return {'servers': servers}
        return self._integration_call(register)

    def mcpClientConnect(self, server_id: str) -> str:
        from core.mcp_client import get_mcp_clients
        return self._integration_call(lambda: get_mcp_clients().connect(server_id))

    def mcpClientHealth(self, server_id: str) -> str:
        from core.mcp_client import get_mcp_clients
        return self._integration_call(lambda: get_mcp_clients().health(server_id))

    def mcpClientTools(self, server_id: str) -> str:
        from core.mcp_client import get_mcp_clients
        return self._integration_call(lambda: get_mcp_clients().tools(server_id))

    def mcpClientCall(self, payload: str) -> str:
        def call():
            from core.mcp_client import get_mcp_clients
            data = json.loads(payload)
            if (not isinstance(data, dict) or set(data) - {'id', 'tool', 'args', 'approved'}
                    or len(payload) > 32000 or type(data.get('approved', False)) is not bool):
                raise ValueError('Chamada inválida.')
            return get_mcp_clients().call(data['id'], data['tool'], data.get('args', {}),
                                          approved=data.get('approved', False))
        return self._integration_call(call)

    def mcpClientRevoke(self, server_id: str) -> str:
        from core.mcp_client import get_mcp_clients
        def revoke():
            manager = get_mcp_clients()
            manager.revoke(server_id)
            return {'servers': manager.list_servers()}
        return self._integration_call(revoke)

    def mcpClientDisconnect(self, server_id: str) -> str:
        from core.mcp_client import get_mcp_clients
        def disconnect():
            manager = get_mcp_clients()
            manager.disconnect(server_id)
            return {'servers': manager.list_servers()}
        return self._integration_call(disconnect)

    def fileEgressStatus(self) -> str:
        from core.file_egress import status
        model = self._controller._config.get_model('chat')
        return self._integration_call(lambda: {'files': status(self._controller.session, model),
            'legacy_blocked': getattr(self._controller.session, 'legacy_file_history', False)})

    def fileEgressSet(self, path: str, approved: bool) -> str:
        def change():
            from core.chat_tools import ReadScope
            from core.file_egress import grant, revoke
            session = self._controller.session
            if type(approved) is not bool:
                raise ValueError('Aprovação deve ser explícita.')
            if approved:
                # Só a pessoa citando/anexando o arquivo pode disponibilizá-lo à concessão.
                import os
                normalized = os.path.normcase(os.path.abspath(path))
                tracked = [path] if normalized in session.local_file_sources else []
                allowed = ReadScope.for_conversation([t.said for t in session.turns], session.files + tracked)
                target = allowed.check(path, want='file')
                grant(session, str(target), self._controller._config.get_model('chat'), approved=True)
            else:
                revoke(session, path)
            return json.loads(self.fileEgressStatus())
        return self._integration_call(change)

    def fileEgressRevokeAll(self) -> str:
        from core.file_egress import revoke
        def change():
            revoke(self._controller.session)
            return json.loads(self.fileEgressStatus())
        return self._integration_call(change)
