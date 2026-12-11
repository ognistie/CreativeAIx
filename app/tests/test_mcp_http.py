"""MCP HTTP real em loopback: autenticação, protocolo, limites e revogação."""
import http.client
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from core.mcp_http import McpHttpServer


class McpHttpTests(unittest.TestCase):
    def setUp(self):
        self.server = McpHttpServer('synthetic-test-token-that-is-not-a-real-credential', max_requests=3).start()
        self.addCleanup(self.server.close)

    def request(self, message=None, *, token=True, method='POST', path='/mcp', extra=None, raw=None):
        connection = http.client.HTTPConnection('127.0.0.1', self.server.port, timeout=5)
        self.addCleanup(connection.close)
        body = raw if raw is not None else json.dumps(message)
        headers = {'Content-Type': 'application/json', 'Accept': 'application/json, text/event-stream'}
        if token:
            headers['Authorization'] = 'Bearer synthetic-test-token-that-is-not-a-real-credential'
        headers.update(extra or {})
        connection.request(method, path, body=body, headers=headers)
        response = connection.getresponse()
        value = response.read()
        return response.status, json.loads(value) if value else None

    def test_initialize_catalog_notification_and_quota(self):
        status, hello = self.request({'jsonrpc': '2.0', 'id': 1, 'method': 'initialize',
                                    'params': {'protocolVersion': '2025-06-18'}})
        self.assertEqual(status, 200)
        self.assertEqual(hello['result']['serverInfo']['name'], 'Creative AIx')
        status, catalog = self.request({'jsonrpc': '2.0', 'id': 2, 'method': 'tools/list'})
        self.assertEqual(status, 200)
        self.assertIn('scoped_artifact_info', [r['name'] for r in catalog['result']['tools']])
        self.assertEqual(self.request({'jsonrpc': '2.0', 'method': 'notifications/initialized'}), (202, None))
        self.assertEqual(self.request({'jsonrpc': '2.0', 'id': 3, 'method': 'ping'})[0], 429)

    def test_auth_origin_host_and_body_limits_are_enforced_before_dispatch(self):
        ping = {'jsonrpc': '2.0', 'id': 1, 'method': 'ping'}
        self.assertEqual(self.request(ping, token=False)[0], 401)
        self.assertEqual(self.request(ping, extra={'Origin': 'https://untrusted.example'})[0], 403)
        self.assertEqual(self.request(ping, extra={'Host': 'untrusted.example'})[0], 403)
        self.assertEqual(self.request(raw='x' * 70000)[0], 413)
        self.assertEqual(self.request(raw='not-json')[0], 400)
        self.assertEqual(self.request(ping, extra={'MCP-Protocol-Version': 'unknown'})[0], 400)
        self.assertEqual(self.request(ping)[0], 200)

    def test_external_legacy_history_is_denied_and_health_has_no_personal_content(self):
        status, data = self.request({'jsonrpc': '2.0', 'id': 1, 'method': 'tools/call',
                                    'params': {'name': 'recent_tasks', 'arguments': {}}})
        self.assertEqual(status, 200)
        self.assertTrue(data['result']['isError'])
        status, health = self.request(method='GET', path='/health')
        self.assertEqual((status, health['scope']), (200, 'loopback'))
        self.assertEqual(self.request(method='GET')[0], 405)

    def test_public_binding_and_weak_auth_are_not_started(self):
        for token, host in (('too-short', '127.0.0.1'), ('x' * 64, '0.0.0.0'), ('x' * 64, '192.0.2.1')):
            with self.assertRaises(ValueError):
                McpHttpServer(token, host=host)


if __name__ == '__main__':
    unittest.main()
