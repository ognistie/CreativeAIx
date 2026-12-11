"""Servidor MCP de leitura (mcp_server.py): protocolo, ferramentas so de leitura, caminhos recusados,
e o processo real conversando por stdio como uma CLI faria."""
import io
import json
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch
from types import SimpleNamespace

APP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP))
import mcp_server


def call(method, params=None, mid=1):
    msg = {"jsonrpc": "2.0", "id": mid, "method": method}
    if params is not None:
        msg["params"] = params
    return mcp_server.handle(msg)


class McpProtocolTests(unittest.TestCase):
    def test_external_memory_uses_factory_only_not_personal_retrieval_approval(self):
        from core.brain import Brain
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / 'factory').mkdir()
            (root / 'personal').mkdir()
            host = Brain(str(root / 'factory'), str(root / 'personal'))
            config = SimpleNamespace(get=lambda key, default=None: str(root / 'factory') if key == 'brain.vault_path' else default)
            with patch('core.brain.get_brain', return_value=host), patch('core.config.get_config', return_value=config), \
                    patch.object(mcp_server, '_factory_brain', None):
                self.assertIs(mcp_server._brain(), host)
                token = mcp_server._EXTERNAL.set(True)
                try:
                    exported = mcp_server._brain()
                    self.assertEqual(exported.store.base, host.store.base)
                    self.assertIsNone(exported.store.personal)
                    exported.store.close()
                finally:
                    mcp_server._EXTERNAL.reset(token)
            host.store.close()

    def test_oversized_tool_result_is_not_emitted_as_an_unbounded_frame(self):
        with patch.object(mcp_server, 'call_tool', return_value='界' * 30000):
            result = call('tools/call', {'name': 'platform_capabilities'})
        self.assertTrue(result['result']['isError'])
        self.assertLess(len(json.dumps(result).encode()), mcp_server.FRAME_LIMIT)

    def test_external_connection_does_not_export_global_history_without_host_scope(self):
        with patch('desktop.history_store.list_all', side_effect=AssertionError('não ler histórico pessoal')):
            for name in ('task_status', 'recent_tasks', 'list_projects'):
                result = call('tools/call', {'name': name, 'arguments': {}})['result']
                self.assertTrue(result['isError'])

    def test_egress_masks_portuguese_passwords_and_quoted_json_literals(self):
        for value in ('senha: segredo123', '{"password":"segredo123"}', 'passwd=segredo123'):
            self.assertNotIn('segredo123', mcp_server._clean(value))

    def test_mcp_reserves_shared_actions_before_dispatch_and_after_restart(self):
        from core.budget_journal import BudgetJournal, Quota
        from core.lab_budget import Budget, RequestLimit, budget_scope
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "quota.sqlite3"
            quota = Quota(1, 2, 1000, 0)
            budget = Budget(0, 10, 2, 1000, lambda: False)
            budget.journal = BudgetJournal(path, "run", quota, quota)
            with budget_scope(budget), patch.object(mcp_server, "_call_tool", return_value="ok") as dispatch:
                self.assertEqual(mcp_server.call_tool("task_status", {}), "ok")
                budget.journal = BudgetJournal(path, "run", quota, quota)
                with self.assertRaises(RequestLimit):
                    mcp_server.call_tool("task_status", {})
                self.assertEqual(dispatch.call_count, 1)

    def test_handshake_list_and_notifications(self):
        r = call("initialize", {"protocolVersion": "2025-06-18", "capabilities": {}})
        self.assertEqual(r["result"]["protocolVersion"], "2025-06-18")
        self.assertIn("tools", r["result"]["capabilities"])
        self.assertIsNone(mcp_server.handle({"jsonrpc": "2.0", "method": "notifications/initialized"}))
        tools = call("tools/list")["result"]["tools"]
        self.assertEqual({t["name"] for t in tools},
                         {"scoped_task_status", "scoped_task_evidence", "scoped_artifact_info", "approved_workflows", "platform_capabilities", "brain_search", "brain_read", "brain_context", "task_status", "recent_tasks", "list_projects"})
        self.assertEqual(r["result"]["serverInfo"]["name"], "Creative AIx")
        self.assertTrue(all(t["annotations"]["readOnlyHint"] for t in tools))
        self.assertEqual(call("nada/disso")["error"]["code"], -32601)
        self.assertEqual(call("tools/call", {"name": "run_command", "arguments": {}})["error"]["code"], -32602)

    def test_tools_are_read_only_and_refuse_paths_outside_the_brain(self):
        for bad in ("../config.yaml", "..\\x.md", ".cerebro/harness.json", "/etc/passwd", "notas.txt", ""):
            with self.subTest(path=bad):
                r = call("tools/call", {"name": "brain_read", "arguments": {"path": bad}})["result"]
                self.assertTrue(r["isError"], r)
        r = call("tools/call", {"name": "brain_search", "arguments": {"query": ""}})["result"]
        self.assertTrue(r["isError"])

    def test_search_and_read_use_the_brain_and_mask_secrets(self):
        class Store:
            def search_memory(self, q, limit=30):
                return [{"rel": "a/Nota.md", "title": "Nota", "snippet": "api_key = sk-abcdefghijklmnopqrstuvwx"}]
            def read_memory(self, rel):
                return "token: abcdefghijklmnop\ncorpo" if rel == "a/Nota.md" else ""
        brain = type("B", (), {"store": Store()})()
        with patch.object(mcp_server, "_brain", return_value=brain):
            text = call("tools/call", {"name": "brain_search", "arguments": {"query": "nota"}})["result"]["content"][0]["text"]
            self.assertIn("a/Nota.md", text)
            self.assertNotIn("sk-abcdefghij", text)
            body = call("tools/call", {"name": "brain_read", "arguments": {"path": "a/Nota.md"}})["result"]
            self.assertFalse(body["isError"])
            self.assertNotIn("abcdefghijklmnop", body["content"][0]["text"])
            self.assertIn("corpo", body["content"][0]["text"])
            self.assertTrue(call("tools/call", {"name": "brain_read", "arguments": {"path": "a/Outra.md"}})["result"]["isError"])

    def test_real_process_over_stdio(self):
        lines = [
            {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-06-18", "capabilities": {}}},
            {"jsonrpc": "2.0", "method": "notifications/initialized"},
            {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
        ]
        p = subprocess.run([sys.executable, str(APP / "mcp_server.py")], input="\n".join(json.dumps(m) for m in lines) + "\nnao-json\n",
                           capture_output=True, text=True, encoding="utf-8", timeout=60)
        replies = [json.loads(l) for l in p.stdout.splitlines() if l.strip()]
        self.assertEqual([r.get("id") for r in replies], [1, 2, None])   # a notificacao nao responde
        self.assertEqual(replies[2]["error"]["code"], -32700)
        self.assertEqual(len(replies[1]["result"]["tools"]), 11)

    def test_invalid_envelopes_and_arguments_never_dispatch(self):
        for message in (None, [], {"id": 1, "method": "ping"},
                        {"jsonrpc": "2.0", "id": True, "method": "ping"},
                        {"jsonrpc": "2.0", "id": "\ud800", "method": "ping"},
                        {"jsonrpc": "2.0", "id": 1, "method": []}):
            with self.subTest(message=message):
                self.assertEqual(mcp_server.handle(message)["error"]["code"], -32600)
        for params in ([], "bad", 2, None):
            with self.subTest(params=params):
                self.assertEqual(call("tools/call", params)["error"]["code"], -32602)
        for name, args in (("brain_search", {}), ("brain_search", {"query": []}),
                           ("brain_search", {"query": "\ud800"}),
                           ("brain_search", {"query": "a" * 2001}),
                           ("recent_tasks", {"limit": True}), ("recent_tasks", {"limit": 31}),
                           ("platform_capabilities", {"model": "modelo-do-cliente"}),
                           ("platform_capabilities", [])):
            with self.subTest(name=name, args=args), patch.object(mcp_server, "_call_tool") as dispatch:
                result = call("tools/call", {"name": name, "arguments": args})
                self.assertEqual(result["error"]["code"], -32602)
                dispatch.assert_not_called()

    def test_bad_frame_does_not_terminate_stdio_or_leak_tool_errors(self):
        messages = ("x" * (mcp_server.FRAME_LIMIT + 1) + "\n"
                    + json.dumps({"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": []}) + "\n"
                    + json.dumps({"jsonrpc": "2.0", "id": 2, "method": "ping"}) + "\n")
        out = io.StringIO()
        mcp_server.serve(io.StringIO(messages), out)
        replies = [json.loads(line) for line in out.getvalue().splitlines()]
        self.assertEqual([reply.get("error", {}).get("code") for reply in replies], [-32600, -32602, None])
        self.assertEqual(replies[-1]["result"], {})
        with patch.object(mcp_server, "call_tool", side_effect=RuntimeError("password=segredo_que_nao_deve_sair")):
            result = call("tools/call", {"name": "platform_capabilities"})["result"]
        self.assertTrue(result["isError"])
        self.assertNotIn("segredo", result["content"][0]["text"])

    def test_capabilities_use_the_host_model_and_never_read_history(self):
        from core.capabilities import Capability
        config = SimpleNamespace(get_model=lambda agent: "deepseek:deepseek-chat")
        with patch("core.config.get_config", return_value=config), \
                patch("core.capabilities.catalog", return_value=[Capability("conversa", "conversar", "disponivel")]) as catalog, \
                patch("desktop.history_store.list_all", side_effect=AssertionError("histórico pessoal")):
            data = json.loads(mcp_server.call_tool("platform_capabilities", {}))
        catalog.assert_called_once_with("deepseek:deepseek-chat")
        self.assertEqual((data["trust"], data["model"]), ("data", "deepseek:deepseek-chat"))
        self.assertEqual(data["capabilities"][0]["status"], "disponivel")

    def test_real_selftest_calls_capabilities_in_disposable_profile(self):
        from core.coding_agents import mcp_selftest
        config = SimpleNamespace(get_model=lambda agent: "claude-sonnet-5")
        with patch("core.config.get_config", return_value=config):
            result = mcp_selftest()
        self.assertTrue(result["ok"], result)
        self.assertTrue(result["capabilities_ok"], result)
        self.assertIn("platform_capabilities", result["tools"])

    def test_real_selftest_preserves_custom_provider_without_credentials(self):
        from core.coding_agents import mcp_selftest
        from core.provider_registry import custom_provider
        provider = custom_provider("minhaia", {"base_url": "https://api.minha.ai/v1", "key_env": "CHAVE_PRIVADA"})
        config = SimpleNamespace(get_model=lambda agent: "minhaia:modelo-7b")
        with patch("core.config.get_config", return_value=config), \
                patch("core.provider_registry.providers", return_value={"minhaia": provider}):
            result = mcp_selftest()
        self.assertTrue(result["ok"], result)

    def test_approved_workflows_export_only_promoted_metadata(self):
        approved = {"id": "a" * 64, "contract": "read-file-v1", "status": "promoted", "runs": 3, "bindings": 2,
                    "path": "C:/privado/arquivo.txt", "content": "conteúdo privado"}
        candidate = {**approved, "status": "candidate"}
        deprecated = {**approved, "status": "deprecated"}
        store = SimpleNamespace(workflow_entries=lambda: [candidate, approved, deprecated])
        with patch("core.learned_plans.get_learned", return_value=store):
            data = json.loads(mcp_server.call_tool("approved_workflows", {}))
        self.assertEqual(data["trust"], "data")
        self.assertEqual(data["workflows"], [{key: approved[key] for key in ("id", "contract", "status", "runs", "bindings")}])
        self.assertNotIn("privado", json.dumps(data))

    def test_status_reads_a_live_foreign_pid_and_distinguishes_exit_from_completion(self):
        from core.task_ledger import TaskLedger
        with tempfile.TemporaryDirectory() as root, \
                subprocess.Popen([sys.executable, "-c", "import sys; sys.stdin.read()"],
                                 stdin=subprocess.PIPE) as owner:
            ledger = TaskLedger(Path(root))
            with patch("core.task_ledger.os.getpid", return_value=owner.pid):
                ledger.begin("finished", "gerar relatório")
                ledger.begin("interrupted", "gerar planilha")

            def status():
                return mcp_server.call_tool('task_status', {})

            with patch("core.task_ledger.get_ledger", return_value=ledger):
                self.assertIn("Estou fazendo agora: gerar planilha", status())
                owner.communicate(timeout=15)
                self.assertIn("Foi interrompido: gerar planilha", status())
                self.assertEqual(ledger.load("interrupted")["state"], "running")
                ledger.finish("interrupted", "failed")
                # A tarefa mais recente vem da data do arquivo: o relogio de arquivos do Windows anda de
                # ~15 ms em ~15 ms, e duas escritas no mesmo tique empatam (a ordem vira alfabetica).
                time.sleep(0.05)
                ledger.finish("finished", "completed")
                self.assertIn("Terminei: gerar relatório", status())


class McpWiringTests(unittest.TestCase):
    def test_reviewable_templates_do_not_modify_clients_or_contain_credentials(self):
        import tomllib
        from core.coding_agents import mcp_connection_templates
        templates = mcp_connection_templates()
        self.assertFalse(templates['changes_external_config'])
        self.assertFalse(templates['contains_credentials'])
        desktop = templates['claude_desktop']['mcpServers']['creative_aix']
        code = templates['claude_code']['mcpServers']['creative_aix']
        codex = tomllib.loads(templates['codex_toml'])['mcp_servers']['creative_aix']
        self.assertEqual(code['type'], 'stdio')
        self.assertEqual(codex['command'], desktop['command'])
        self.assertEqual(codex['args'], desktop['args'])
        self.assertFalse(templates['chatgpt']['stdio_is_sufficient'])

    def test_cli_commands_carry_the_server_only_when_enabled(self):
        from core.coding_agents import build_command, MCP_NAME
        claude = build_command("claude", ["claude.exe"], "C:/p", mcp=True)
        cfg = json.loads(claude[claude.index("--mcp-config") + 1])
        self.assertTrue(cfg["mcpServers"][MCP_NAME]["args"][0].endswith("mcp_server.py"))
        self.assertEqual(claude[claude.index("--allowedTools") + 1], f"mcp__{MCP_NAME}")
        self.assertIn("--restricted", claude)
        codex = build_command("codex", ["codex.exe"], "C:/p", mcp=True)
        self.assertIn(f"mcp_servers.{MCP_NAME}.command=", " ".join(codex))
        self.assertNotIn("--mcp-config", build_command("claude", ["claude.exe"], "C:/p"))
        self.assertNotIn("-c", build_command("codex", ["codex.exe"], "C:/p"))

    def test_settings_toggle_wins_over_config(self):
        from core import coding_agents
        with patch("core.user_settings.load", return_value={"coding_mcp": False}):
            self.assertFalse(coding_agents.use_mcp({"mcp": True}))
        with patch("core.user_settings.load", return_value={}):
            self.assertTrue(coding_agents.use_mcp({}))
            self.assertFalse(coding_agents.use_mcp({"mcp": False}))

    def test_cli_job_allows_more_processes_than_the_code_worker(self):
        from core import process_runner
        self.assertGreaterEqual(process_runner.STREAM_MAX_PROCESSES, 32)
        seen = {}
        real = process_runner._attach_job
        def spy(proc, max_processes=8, max_memory=1 << 30):
            seen["n"] = max_processes
            return real(proc, max_processes, max_memory)
        with patch.object(process_runner, "_attach_job", spy):
            # 12 processos filhos ao mesmo tempo: com o limite antigo (8) o Windows negava a criacao
            code = ("import subprocess,sys;ps=[subprocess.Popen([sys.executable,'-c','import time;time.sleep(1)']) for _ in range(12)];"
                    "[p.wait() for p in ps];print('ok')")
            out = []
            r = process_runner.stream_process([sys.executable, "-c", code], cwd=str(APP), on_line=out.append, timeout=60)
        self.assertEqual(seen["n"], process_runner.STREAM_MAX_PROCESSES)
        self.assertEqual(r["status"], "succeeded", r)
        self.assertIn("ok", out)


if __name__ == "__main__":
    unittest.main()
