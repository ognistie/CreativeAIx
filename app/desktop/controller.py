"""
Controller — orquestra agentes e emite eventos para o EventBus.

E o equivalente desktop do antigo `ui/server.py:_run()`. Mesma logica de
execucao, mesmos contratos, MESMOS modulos do core/agents (zero
modificacao). A unica diferenca: em vez de `socketio.emit('phase', ...)`,
chamamos `bus.emit('phase', ...)`.

Mantem 1-pra-1 os eventos esperados pelo antigo frontend, mais 2 novos:
    log              — feed estruturado (level/agent/msg/ts)
    history_changed  — uma execucao foi gravada no historico
"""

from __future__ import annotations

import os
import secrets
import threading
import time
import traceback
from datetime import datetime
from typing import Any, Dict, Optional

from desktop.event_bus import bus
from desktop import history_store
from desktop.controller_gates import GateMixin
from desktop.controller_reply import ReplyMixin
from desktop.controller_telemetry import TelemetryMixin


# Imports dos agentes/core acontecem dentro do __init__ para evitar
# carregar dependencias pesadas (anthropic, playwright) ao importar este
# modulo em testes.

NO_SCREENSHOT = {
    "wait", "hotkey", "type_text", "app_type", "app_search", "focus_window",
    "vision_click", "vision_type", "uia_click", "uia_type", "run_python",
    "run_command", "write_file", "create_folder", "read_file", "list_files",
    "move_file", "copy_file", "delete_file", "find_files", "pip_install",
    "excel_write", "wait_for_window", "wait_for_element", "browser_read", "open_path", "browser_task", "app_task", "edit_project",
    "revert_project", "blank_document",
}
# So cliques repetem sozinhos. Digitar de novo depois de uma falha que ja digitou parte do texto duplicaria o
# texto (a conferencia pode falhar com o texto ja no campo); vision_type ja tenta achar o campo duas vezes.
RETRY_ACTIONS = {"vision_click", "uia_click", "browser_click"}


def should_retry(action: str, result: dict, dry_run: bool = False) -> bool:
    """Repete um clique uma vez so quando o alvo nem foi achado ("❌"). Um clique que aconteceu e so nao mudou a
    pagina ("⚠️ ... sem efeito") nao repete: Curtir/Seguir alternariam duas vezes."""
    return (not result.get("success", True) and action in RETRY_ACTIONS and not dry_run
            and str(result.get("result", "")).lstrip().startswith("❌"))


MAX_TASK_LENGTH = 2000
_FAILURE = "Algo deu errado do meu lado e a tarefa parou. O detalhe técnico ficou no registro local."


def user_error(exc: BaseException) -> str:
    """Mensagem de falha para a tela. Exceções de regra (ValueError, PermissionError...) já trazem frase pronta
    para a pessoa; erro interno ("KeyError: 'x'", "[WinError 2]...") nunca vai cru para a interface."""
    text = str(exc).strip()
    if (isinstance(exc, (ValueError, PermissionError, RuntimeError, TimeoutError)) and text and len(text) <= 300
            and "\n" not in text and "Traceback" not in text and not text.startswith("[WinError")):
        return text
    return _FAILURE


# Parametros do plano que carregam CONTEUDO do usuario (o que "a mesma mensagem" retoma)
_CONTENT_KEYS = ("message", "text", "query", "content", "subject", "person", "to", "url", "filename", "name")


def turn_content(subtasks: list, request: str = "") -> str:
    """Conteudo literal de um pedido, a partir do plano: o que cada agente recebeu para fazer
    + os campos de conteudo (mensagem, texto, busca, destinatario...). So entra o que NAO esta
    no pedido entendido (o contexto ja mostra o pedido; repetir so gasta tokens)."""
    seen = (request or "").lower()
    parts = []
    for s in subtasks or []:
        task = str(s.get("task") or "").strip()
        if task and task.lower() not in seen:
            parts.append(f"{(s.get('agent') or '').upper()}: {task}")
            seen += " " + task.lower()
        params = s.get("params") or {}
        for k in _CONTENT_KEYS:
            v = params.get(k)
            if isinstance(v, str) and v.strip() and v.strip().lower() not in seen:
                parts.append(f'{k}="{v.strip()}"')
                seen += " " + v.strip().lower()
    return " | ".join(parts)


class Controller(ReplyMixin, GateMixin, TelemetryMixin):
    """Coracao do desktop. Executa tarefas em background e publica eventos."""

    # Troca de conversa (nova/abrir) x resposta escrita em segundo plano: a resposta de um pedido so e
    # gravada na conversa dele. Na classe porque os testes montam o Controller com __new__.
    _session_lock = threading.RLock()

    def __init__(self) -> None:
        from agents.maestro import Maestro
        from agents.data_agent import DataAgent
        from agents.web_agent import WebAgent
        from agents.code_agent import CodeAgent
        from agents.desktop_agent import DesktopAgent
        from agents.file_agent import FileAgent
        from core.automation import AutomationEngine
        from core.capture import ScreenCapture
        from core.narrator import ReportNarrator
        from core.context_manager import ContextManager
        from core.ai_client import get_client
        from agents.memory_agent import MemoryAgent

        self._ContextManager = ContextManager
        self._ai_client = get_client()
        from core.config import get_config
        self._config = get_config()
        self._ai_client.on_progress = self._on_llm_progress
        self.memory = MemoryAgent()
        from core.brain import get_brain
        self._brain = get_brain()
        self.maestro = Maestro(memory=self.memory)
        from agents.extcode_agent import ExtCodeAgent
        self.agents = {
            "DATA": DataAgent(),
            "WEB": WebAgent(),
            "CODE": CodeAgent(),
            "DESKTOP": DesktopAgent(),
            "FILE": FileAgent(),
            "EXTCODE": ExtCodeAgent(),
        }
        self.engine = AutomationEngine()
        self.capture = ScreenCapture()
        self.narrator = ReportNarrator()

        # Cleanup automatico de arquivos antigos no startup
        try:
            from scripts.cleanup_old_files import run_cleanup
            stats = run_cleanup(verbose=False)
            if stats["removed"]:
                print(f"  [cleanup] {stats['removed']} arquivos antigos removidos "
                      f"({stats['bytes_freed'] / 1024 / 1024:.1f} MB liberados)")
        except Exception as e:
            print(f"  [cleanup] falhou (nao critico): {e}")

        # Memoria: tira do caminho workflows de formatos antigos (v5-)
        try:
            moved = self.memory.purge_legacy()["moved"]
            if moved:
                print(f"  [memoria] {moved} workflow(s) de formato antigo movidos para .legacy/")
        except Exception as e:
            print(f"  [memoria] limpeza falhou (nao critico): {e}")

        # Conversa: o que foi feito e o que ficou aberto, entre pedidos
        from core.session import Session
        self.session = Session()
        self.session.restore_active()
        # Pedido falado ja entendido COM a conversa (continua em qual alvo?): evita
        # a 2a chamada do resolvedor. Chave = texto do pedido; validado em followup.from_hint.
        self._voice_hints: Dict[str, dict] = {}

        # Tarefa que ficou sem fim na ultima vez (o app caiu ou foi fechado no meio). Nada e repetido.
        try:
            from core.task_ledger import get_ledger
            self.interrupted_tasks = get_ledger().recover()
            for lost in self.interrupted_tasks:
                print(f"  [tarefas] interrompida: {lost['id']} ({len(lost['steps_uncertain'])} passo(s) sem resultado conhecido)")
        except Exception as e:
            self.interrupted_tasks = []
            print(f"  [tarefas] recuperacao falhou (nao critico): {type(e).__name__}")
        try:                # documentos: só restos de publicação interrompida; retenção só se configurada
            from core.document_artifact import cleanup
            cleanup(retention_days=max(0, int(get_config().get("documents.retention_days", 0) or 0)))
        except Exception as e:
            print(f"  [documentos] limpeza falhou (nao critico): {type(e).__name__}")

        self.state = {"running": False}
        self._cancel_event = threading.Event()
        # Revisao do plano (opcao em Configuracoes): o pedido espera o "Executar" do usuario
        self._plan_gate = threading.Event()
        self._plan_ok = False
        self._plan_token = ""
        self._plan_skip: set = set()     # passos (1..n) que a pessoa pulou na revisao do plano
        self._effect_deadline = 0.0
        self._effect_sequence = 1000
        self._effect_code = ""
        self._lock = threading.Lock()
        # Cada execucao recebe um id. Uma thread cancelada que ainda esteja
        # presa (ex.: aguardando a API) nao pode emitir eventos na tela da
        # tarefa seguinte nem desligar o estado "running" dela.
        self._run_id = 0
        self._tls = threading.local()

    # ──────────────────────────────────────────────────────────────────
    #  API publica (consumida pelo Bridge)
    # ──────────────────────────────────────────────────────────────────

    def execute_task(self, task: str, dry_run: bool = False,
                     generate_report: bool = True, *, source: str = "text", heard: str = "",
                     session_id: Optional[str] = None) -> bool:
        """Dispara execucao em thread separada."""
        task = (task or "").strip()
        if not task:
            bus.emit("error", {"msg": "Tarefa vazia."})
            return False
        if len(task) > MAX_TASK_LENGTH:
            bus.emit("error",
                     {"msg": f"Tarefa muito longa (max {MAX_TASK_LENGTH} chars)."})
            return False
        with self._lock:
            if session_id is not None and self.session.id != session_id:
                return False
            if self.state["running"]:
                if source != "voice":
                    stopping = self._cancel_event.is_set()
                    bus.emit("error", {"msg": "Ainda estou parando a tarefa anterior. Tente de novo em alguns segundos."
                                       if stopping else "Ja existe uma execucao em andamento."})
                return False
            self.state["running"] = True
            self.state["task"] = task[:200]          # a tela Atividade mostra o que esta rodando
            self._cancel_event.clear()
            self._run_id += 1
            run_id = self._run_id

        if source == "voice":
            # A interface observa; a execução não depende de uma chamada de volta do React.
            bus.emit("voice_command", {"text": task, "heard": heard, "executing": True,
                                       "run_id": run_id, "session_id": self.session.id})

        queued_at = time.perf_counter()

        def run():
            self._tls.voice = source == "voice"
            self._tls.queued_at = queued_at          # C6: tempo de fila até a thread começar
            self._run(task, dry_run, generate_report, run_id)

        threading.Thread(target=run, daemon=True).start()
        return True

    def voice_hint(self, text: str, hint: dict) -> None:
        """A voz avisa como o pedido foi entendido (kind/target) antes de envia-lo a tela."""
        self._voice_hints = {**dict(list(self._voice_hints.items())[-4:]), (text or "").strip(): hint}

    def new_session(self) -> None:
        """Nova conversa: esquece pedidos anteriores e o que estava aberto."""
        with self._lock:
            if self.state["running"]:
                return
            with self._session_lock:
                self.session.reset()
                self.session.remember_active("")
            bus.emit("session_reset", {"session": self.session.id})

    # ── conversas salvas ─────────────────────────────────────────────
    def list_conversations(self) -> list:
        from core.session import Session
        return Session.list_saved()

    def open_conversation(self, sid: str) -> Optional[dict]:
        """Retoma uma conversa salva: o historico volta para a tela e o contexto
        (pedidos, respostas, o que ainda estiver aberto) volta para o agente."""
        from core.session import Session
        data = Session.read_saved(sid)
        if not data:
            return None
        with self._lock:
            if self.state["running"]:
                return None
            with self._session_lock:
                self.session.load(data)
                self.session.remember_active(sid)
            bus.emit("session_reset", {"session": self.session.id, "loaded": True})
        return data


    def attach_files(self, paths: list) -> list:
        """Anexos do usuario (+ ou arrastar): entram na conversa como arquivos que o assistente
        pode ler ("resume esta planilha") e o pedido cita o caminho para os agentes."""
        ok = [p for p in (paths or []) if isinstance(p, str) and os.path.isfile(p)]
        if ok:
            self.session.remember_files(ok)
        return ok


    def force_stop(self) -> None:
        """Cancela execucao em andamento."""
        with self._lock:
            self._plan_ok = False
            self._plan_token = ""
            self._cancel_event.set()
            self._plan_gate.set()       # um plano esperando aprovacao tambem para
        bus.emit("cancelled", {"msg": "Cancelamento solicitado; aguardando encerramento."})

    # ──────────────────────────────────────────────────────────────────
    #  Loop interno (porta de ui/server.py:_run)
    # ──────────────────────────────────────────────────────────────────

    @staticmethod
    def _ledger_call(method, *args, **kwargs) -> None:
        """O registro de tarefas nunca pode derrubar a execucao que ele observa."""
        try:
            method(*args, **kwargs)
        except Exception as error:
            print(f"  [Registro de tarefas] falhou: {type(error).__name__}")

    def _learn_from_run(self, task, subtasks, run, entry, *, all_success, skipped, learn_source, records,
                        task_id, goal_verified, workflow_steps=None, workflow=None) -> None:
        """O que a execução ensina, depois dos passos. Nenhuma falha daqui muda o resultado da tarefa.

        Rota: agentes + tipo de ação (sem conteúdo), só com objetivo verificado. Plano aprendido: o resultado
        ensina (ou desensina) o molde do pedido; só planos do Maestro ou já aprendidos (atalho sem IA não
        precisa) e passo pulado na revisão não conta como sucesso do plano."""
        if goal_verified:
            try:
                mem = self.memory.record(task, subtasks, all_success, run=run)
                if mem.get("saved"):
                    from core.panorama import activity
                    activity("learning", agent="MAESTRO", status="completed", action="route_recorded")
                    self._log("INFO", "MEMORY", f"Rota registrada ({'sucesso' if all_success else 'falha'})")
            except Exception as mem_err:
                self._log("WARN", "MEMORY", f"Falha ao registrar rota: {mem_err}")
        if not skipped and workflow_steps is not None:
            try:
                from core.learned_plans import get_learned
                state = get_learned().observe_workflow(task, {'subtasks': subtasks}, run,
                    workflow_steps.get(1, []), success=all_success, replayed=workflow is not None)
                if state:
                    entry['workflow_learning'] = state
                if workflow is not None:
                    entry['workflow_id'] = workflow['id']
            except Exception as workflow_error:
                self._log('WARN', 'MEMORY', f'Workflow não registrado: {type(workflow_error).__name__}')
        if learn_source is None or not records or skipped \
                or not (learn_source.get("learned_key") or not learn_source.get("fast_path")):
            return
        try:
            from core.learned_plans import get_learned
            status = (get_learned().observe_execution(task, learn_source, all_success, records=records,
                                                      run_id=task_id, run=run) if self._alive() else None)
            entry["learned"] = bool(learn_source.get("learned_key"))
            if status == "promoted" and not learn_source.get("learned_key"):
                from core.panorama import activity
                activity("learning", agent="MAESTRO", status="verified", action="plan_promoted")
                self._log("INFO", "MEMORY", "Aprendi este tipo de pedido: das próximas vezes, sem chamar a IA")
            elif status in ("candidate", "blocked") and learn_source.get("learned_key"):
                self._log("WARN", "MEMORY", "O plano aprendido falhou; volto a planejar com a IA")
        except Exception as learn_err:
            self._log("WARN", "MEMORY", f"Aprendizado não registrado: {type(learn_err).__name__}")

    @staticmethod
    def _dependency_context(ctx_mgr, dep):
        """Saída já extraída do nó de que este depende, no formato que os agentes recebem."""
        if dep is None:
            return None
        try:
            extracted = ctx_mgr.get(int(dep))
        except (ValueError, TypeError):
            return None
        if not extracted:
            return None
        return {"agent": extracted.get("agent"), "results": extracted.get("output", []),
                "files": extracted.get("files", []), "folder": extracted.get("folder"),
                "primary_path": extracted.get("primary_path"), "url": extracted.get("url")}

    @staticmethod
    def _agent_plan(agent, agent_name, agent_task, original_task, subtask_params, legacy_ctx, *, workflow=None):
        if workflow is not None and agent_name == 'FILE':
            from core.learned_workflows import replay_steps
            steps = replay_steps(workflow, original_task)
            if steps is not None:
                return {'steps': steps, 'agent': 'FILE', 'workflow_id': workflow['id']}
        # DESKTOP com app recebe os próprios parâmetros como contexto; os demais, a saída da dependência.
        if agent_name == "DESKTOP" and subtask_params.get("app"):
            return agent.plan({"task": agent_task, "params": subtask_params, "original_task": original_task},
                              context=subtask_params)
        return agent.plan({"task": agent_task, "original_task": original_task, "params": subtask_params},
                          context=legacy_ctx)

    def _recover_plan(self, run, node, agent, agent_name, agent_plan, agent_task, original_task,
                      subtask_params, legacy_ctx, ledger, task_id):
        """Plano pendente ilegível: recupera o exato ou pede ao mesmo agente de novo, antes de qualquer efeito."""
        repaired = run.recover_pending_plan(node, agent_name, agent_plan)
        if repaired is None:
            def propose_again():
                replacement = agent_task
                if run.pending_replanner is not None:
                    proposed = run.pending_replanner(node.id, agent_task)
                    if (not isinstance(proposed, dict) or set(proposed) != {"node", "task"}
                            or type(proposed["node"]) is not int or proposed["node"] != node.id
                            or not isinstance(proposed["task"], str)
                            or not 1 <= len(proposed["task"].strip()) <= 4000):
                        return None
                    replacement = proposed["task"]
                context = dict(subtask_params if agent_name == "DESKTOP" and subtask_params.get("app")
                               else legacy_ctx or {})
                context["planning_observation"] = {
                    "failure": "decode", "effect_started": False,
                    "instruction": "Reconstrua o plano do mesmo pedido no formato exigido pelo agente."}
                return agent.plan({"task": replacement, "original_task": original_task,
                                   "params": subtask_params}, context=context)
            repaired = run.replan_pending(node, agent_plan, propose_again)
            if repaired is not None:
                repaired = {**repaired, "recovery_strategy": "semantic_pending_plan"}
        if not repaired:
            return agent_plan
        self._ledger_call(ledger.note, task_id, "planning_recovery",
                          subtask=node.id, strategy=repaired["recovery_strategy"])
        return repaired

    def _absorb_step_artifacts(self, result, entry, si, agent_name):
        """Só artefato com conferência independente aprovada entra no histórico da tarefa."""
        artifacts = result.get("artifacts")
        if not isinstance(artifacts, dict) or (result.get("independent_check") or {}).get("ok") is not True:
            return
        for field in ("folder", "files", "documents", "url"):
            if artifacts.get(field):
                entry["artifacts"][field] = artifacts[field]
        if artifacts.get("documents"):
            self.session.remember_files(artifacts.get("files", []))
        self._emit("context_extracted", {"subtask": si + 1, "agent": agent_name, **artifacts})

    def _audit_step(self, agent_name, action, params, result, start_time, entry):
        duration = int((time.time() - start_time) * 1000)
        tool = entry.setdefault("tools", {}).setdefault(action, {"calls": 0, "ms": 0, "failures": 0})
        tool["calls"] += 1
        tool["ms"] += duration
        tool["failures"] += int(not result.get("success", False))
        try:
            from core.action_logger import log_action
            log_action(agent_name, action, params, result, duration_ms=duration)
        except Exception as exc:     # a trilha de auditoria falhou: avisa, sem derrubar o passo
            self._log("WARN", agent_name, f"Registro de ação não gravado: {type(exc).__name__}")

    def _arm_engine(self, run, agent_name, said, task_id, ledger, from_voice, dry_run, document_parent, current_step):
        """Executor deste nó: parada, escopo do efeito, confirmação e rastro de progresso no registro."""
        engine = self.engine
        # Acoes longas (piloto do navegador) param no Esc e narram cada turno
        engine.should_stop = run.interrupted
        engine.current_agent = agent_name
        engine.authorized_task = said
        engine.effect_scope = task_id      # cada efeito no maximo uma vez nesta tarefa
        engine.effect_session = self.session.id
        engine.document_parent = document_parent
        engine.confirm_effect = lambda question: self._wait_effect(question, from_voice)

        def copy_probe(source, destination):
            if not dry_run:
                self._ledger_call(ledger.copy_intent, task_id, current_step(), source, destination)
        engine.copy_probe = copy_probe

        def on_progress(msg):
            self._log("INFO", agent_name, msg)
            # O piloto age por dentro de um passo: e o rastro do que ele ja fez se o app cair
            self._ledger_call(ledger.progress, task_id, current_step(), msg)
        engine.on_progress = on_progress

    def _report_step_done(self, result, agent_name, action, desc, step_n, *, total, progress, capture):
        cap = None
        if capture and self._config.get("privacy.capture_enabled", False) and action not in NO_SCREENSHOT:
            try:
                cap = self.capture.capture_step(step_n, desc, action, result.get("result", ""))
            except Exception:
                pass
        self._emit("step_done", {
            "step": step_n, "total": total,
            "ok": result.get("success", False),
            "verified": result.get("verified") is True,
            "outcome": result["outcome"],
            "result": result.get("result", ""),
            "desc": f"[{agent_name}] {desc}",
            "action": action,
            "screenshot": cap.get("filename") if cap and cap.get("filename") else None,
            "progress": progress,
        })

    def _absorb_extraction(self, ctx_mgr, si, node_id, agent_name, subtask_params, sub_results, verified_text,
                           ws_snapshot, entry, turn, sub_ok, ledger, task_id):
        """Saída do nó vira contexto dos dependentes, do histórico e da sessão."""
        extracted = ctx_mgr.extract(
            subtask_index=si,
            agent_name=agent_name,
            step_results=sub_results,
            engine_workspace=self.engine.workspace,
            workspace_snapshot=ws_snapshot,
            verified_text=tuple(verified_text),
        )
        if (extracted.get("files") or extracted.get("folder")
                or extracted.get("url")):
            self._emit("context_extracted", {
                "subtask": si + 1,
                "agent": agent_name,
                "folder": extracted.get("folder"),
                "files": extracted.get("files", []),
                "primary_path": extracted.get("primary_path"),
                "url": extracted.get("url"),
            })
            # Acumula no historico
            if extracted.get("documents"):
                entry["artifacts"]["documents"] = extracted["documents"]
            if extracted.get("folder"):
                entry["artifacts"]["folder"] = extracted.get("folder")
            if extracted.get("files"):
                entry["artifacts"]["files"] = extracted.get("files", [])
            if extracted.get("url"):
                entry["artifacts"]["url"] = extracted.get("url")
        # O que ficou aberto vira contexto do proximo pedido
        from core.observer import observe
        if agent_name == "CODE" and extracted.get("documents"):
            self.session.remember_files(extracted.get("files", []))
            seen = None
        else:
            seen = observe(agent_name, subtask_params, extracted, self.session)
        if seen:
            self._log("INFO", agent_name, f"Sessao: {seen}")
        if extracted.get("summary") or extracted.get("text"):
            turn["summary"] = extracted.get("summary") or extracted.get("text", "")[:400]

        if sub_ok:
            ctx_mgr.persist_output(ledger, task_id, node_id, session=self.session.id)

    def _is_current(self) -> bool:
        """True na thread da execucao ativa (ou fora de qualquer execucao)."""
        rid = getattr(self._tls, "run_id", None)
        return rid is None or rid == self._run_id

    def _alive(self) -> bool:
        """A execucao desta thread deve continuar?"""
        cancelled = getattr(self, "_cancel_event", None)
        return self.state["running"] and self._is_current() and not (cancelled and cancelled.is_set())

    def _emit(self, event: str, payload: Any = None) -> None:
        if self._is_current():
            from core.panorama import capture_event
            capture_event(event, payload)
            self._touch()                  # qualquer evento da tarefa conta como avanco para o vigia
            bus.emit(event, payload)


    def _run(self, task: str, dry_run: bool, gen_report: bool,
             run_id: int = 0) -> None:
        self._tls.run_id = run_id or self._run_id
        from core.ai_client import bind_cancel
        from core.lab_budget import Budget, budget_scope
        from core.run_context import RunContext
        bind_cancel(lambda: not self._alive())
        self._touch()
        self._start_watchdog(self._tls.run_id)
        try:
            self._tls.resume = None
            from core.conventional_resume import analyze as analyze_resume, parse as parse_resume
            resume_id = parse_resume(task) if not getattr(self._tls, "voice", False) else None
            if resume_id:
                from core.task_ledger import get_ledger
                self._tls.resume = analyze_resume(get_ledger(), resume_id, session=self.session.id)
                if self._tls.resume.resumable:
                    task = self._tls.resume.goal       # contrato e políticas valem para o pedido ORIGINAL
            config = getattr(self, "_config", {})
            usd = float(config.get("execution.model_budget_usd", 0))
            timeout = float(config.get("execution.run_limit_s", 0))
            cancelled = lambda: not self._alive()
            from core.lab_budget import current as current_budget
            outer_budget = current_budget.get()
            parent_journal = (outer_budget._parent_journal or outer_budget.journal) if outer_budget else None
            budget = Budget(usd, timeout if timeout > 0 else 0,
                            int(config.get("execution.model_call_limit", 30)),
                            int(config.get("execution.model_token_limit", 300000)), cancelled,
                            parent_journal=parent_journal) if usd > 0 else outer_budget
            deadline = budget.deadline if budget else time.monotonic() + timeout if timeout > 0 else None
            from core.file_contracts import conversation_roots
            run = RunContext(task, cancelled, deadline, budget, dry_run=dry_run,
                             file_roots=tuple(conversation_roots(self.session)))
            from core.effect_observation import EffectObserver
            run.effect_observer = EffectObserver(self.engine)
            from core.egress import offline
            if budget is not None and deadline is not None and config.get("execution.model_replan", False) is True and not offline():
                from core.objective_replanner import choose_read_strategy, choose_strategy
                run.read_replanner = lambda observation, choices: choose_read_strategy(
                    self._ai_client, config.get_model("maestro"), observation, choices)
                def replan_graph(objective, observation, choices):
                    with budget_scope(budget):
                        proposed = choose_strategy(self._ai_client, config.get_model("maestro"),
                                                   objective, observation, choices)
                    if not isinstance(proposed, dict) or set(proposed) != {"strategy"}:
                        return None
                    return proposed["strategy"]
                run.graph_replanner = replan_graph
                from core.objective_replanner import propose_subtask
                run.pending_replanner = lambda node, pending: propose_subtask(
                    self._ai_client, config.get_model("maestro"), run.contract.original, node, pending)
                if config.get("execution.graph_patch", False) is True:
                    from core.objective_replanner import propose_graph_patch

                    def patch_graph(state):
                        try:
                            with budget_scope(budget):
                                return propose_graph_patch(self._ai_client, config.get_model("maestro"),
                                                           run.contract.original, state, set(self.agents))
                        except (RuntimeError, ValueError):
                            return None
                    run.graph_patcher = patch_graph
            bind_cancel(run.interrupted)
            from core.panorama import ActivityTrace, activity_scope, activity
            trace = ActivityTrace(self._tls.run_id, lambda e: self._emit("cognitive_activity", e))
            self._tls.cognitive_trace = trace
            from core.phase_timing import PhaseClock, scope as phase_scope
            clock = PhaseClock(getattr(self._tls, "queued_at", None))
            self._tls.queued_at, self._tls.phase_clock = None, clock
            from core.memory_types import access_scope
            from core.file_egress import scope as file_egress_scope
            with file_egress_scope(self.session, lambda question: self._wait_effect(question, False)), \
                    budget_scope(run.budget), activity_scope(trace), phase_scope(clock), access_scope(
                    self.session.id, allow_personal=config.get('memory.allow_personal_retrieval', False) is True):
                self._run_inner(task, dry_run, gen_report, run_id, run=run)
        except Exception as error:
            # Falha antes do try interno (registro, metricas): a tarefa termina com erro em vez de deixar o app
            # "ocupado" para sempre
            self._log("ERROR", "SYSTEM", f"Falha ao iniciar a tarefa: {type(error).__name__}: {error}",
                      {"trace": traceback.format_exc()})
            self._emit("error", {"msg": "Não consegui iniciar a tarefa. " + user_error(error)})
            self._emit("execution_finished", {"run_id": self._tls.run_id, "success": False, "status": "failed"})
        finally:
            bind_cancel(None)
            # O escopo de arquivos da conversa vale so para este pedido (a thread pode ser reaproveitada)
            from core.file_contracts import CONVERSATION_ROOTS
            CONVERSATION_ROOTS.set(())
            with self._lock:
                if self._is_current():
                    self.state["running"] = False

    # Tarefa sem nenhum avanco (passo, andamento do piloto, texto do modelo) por esse tempo e interrompida.
    # Esperas pela pessoa (revisao do plano, confirmacao de efeito) nao contam.
    IDLE_LIMIT_S = 300

    def _touch(self) -> None:
        self._last_activity = time.monotonic()

    def _start_watchdog(self, run_id: int) -> None:
        limit = float(self._config.get("execution.idle_limit_s", self.IDLE_LIMIT_S) or self.IDLE_LIMIT_S) \
            if getattr(self, "_config", None) else self.IDLE_LIMIT_S

        def watch():
            while True:
                # Espera no evento (não em time.sleep): cancelar acorda o vigia na hora, e o laço nunca vira espera
                # ocupada se o relógio estiver substituído (testes que trocam time.sleep).
                self._cancel_event.wait(2)
                with self._lock:
                    if not self.state.get("running") or self._run_id != run_id or self._cancel_event.is_set():
                        return
                    waiting_person = bool(getattr(self, "_plan_token", ""))
                if waiting_person:
                    self._touch()
                    continue
                idle = time.monotonic() - getattr(self, "_last_activity", time.monotonic())
                if idle > limit:
                    with self._lock:
                        if self._run_id != run_id or not self.state.get("running"):
                            return
                        self._watchdog_fired = run_id
                        self._cancel_event.set()
                        self._plan_gate.set()
                    bus.emit("cancelled", {"msg": f"Parei: a tarefa ficou {idle:.0f} s sem avançar."})
                    return
        threading.Thread(target=watch, daemon=True, name="task-watchdog").start()

    def _run_inner(self, task: str, dry_run: bool, gen_report: bool,
                   run_id: int = 0, *, run) -> None:
        all_success = True
        task_start = time.time()
        metrics_before = self._ai_client.metrics
        entry = history_store.new_execution(task, dry_run=dry_run)
        # A tela casa eventos atrasados (resposta em segundo plano, historico) pela execucao, nao pelo texto:
        # repetir o mesmo pedido fazia a resposta da execucao anterior cair na nova.
        entry["run_id"] = self._tls.run_id
        # Registro duravel: esta tarefa sobrevive a uma queda do app (core/task_ledger.py).
        # So observa: falhar aqui nao muda o resultado da execucao.
        from core.task_ledger import get_ledger
        run.ledger, run.task_id = get_ledger(), entry["id"]
        ledger, task_id = run.ledger, run.task_id
        trace = getattr(self._tls, "cognitive_trace", None)
        if trace is not None:
            trace.task_id = task_id            # G0: eventos da tela, histórico e ledger com o mesmo id
        voice_source = getattr(self._tls, "voice", False) is True
        self._ledger_call(ledger.begin, task_id, task, source="voz" if voice_source or task.strip() in self._voice_hints else "texto",
                          dry_run=dry_run, session_id=self.session.id)
        brain_plan = None
        from core.goal import assess
        from dataclasses import asdict
        skipped_steps = set()
        all_records = run.evidence
        said = task
        turn = {"kind": "new", "agents": [], "summary": "", "recorded": False, "content": ""}
        turn["voice"] = voice_source
        entry["session_id"] = self.session.id
        # Onde o tempo foi (ms por fase): base para medir latencia (scripts/latency_report.py)
        timing = {"resolve": 0, "maestro": 0, "agent_plan": 0, "steps": 0}
        entry["timing"] = timing
        t_mark = time.time()

        def lap(phase: str) -> None:
            nonlocal t_mark
            now = time.time()
            timing[phase] += int((now - t_mark) * 1000)
            t_mark = now

        try:
            if ledger.enabled and not dry_run:
                run.bind_budget_journal(ledger.root, self._config.get("execution.per_agent_quota", {}))
            self._emit("phase", {"phase": "maestro", "msg": "Entendendo o pedido...", "run_id": self._tls.run_id})
            from core.panorama import activity
            activity("stimulus", status="started")
            self._log("INFO", "MAESTRO", f"Recebida tarefa: {task[:80]}")

            # Conversa: "agora abra esse segundo video" vira um pedido
            # completo, apontando para o que ficou aberto antes.
            from core.followup import from_hint, resolve
            # So a origem real conta: um texto digitado igual a uma dica de voz recente pulava a revisao do plano
            from_voice = voice_source
            from core import document_workbook, resumable_reads
            from core.document_artifact import requested_format
            artifact_format = requested_format(said) if not from_voice else ""
            document_request = document_workbook.request(said) if not from_voice else None
            read_request = resumable_reads.parse(said) if not from_voice else None
            if said.lstrip().startswith("/planilha-documento") and not document_request:
                raise ValueError('Digite /planilha-documento "caminho absoluto do arquivo.txt".')
            resume = getattr(self._tls, "resume", None)
            self._tls.resume = None
            if resume is not None and not resume.resumable:
                entry["error"] = "Retomada recusada: " + resume.reason
                self._emit("error", {"msg": entry["error"]})
                self._log("WARN", "MAESTRO", entry["error"])
                turn["recorded"] = True
                return
            if resume is not None and getattr(run, "journal", None) is not None:
                # Orçamento: o que a tarefa interrompida gastou conta contra a retomada (reinício não devolve saldo)
                from core.budget_journal import BudgetDenied
                try:
                    run.journal.inherit(resume.task_id)
                except BudgetDenied as denied:
                    entry["error"] = "Retomada recusada: " + str(denied)
                    self._emit("error", {"msg": entry["error"]})
                    turn["recorded"] = True
                    return
            if resume is not None:
                self._ledger_call(ledger.note, task_id, "resumes", source=resume.task_id,
                                  done=sorted(resume.done), rerun=sorted(resume.rerun))
                self._log("INFO", "MAESTRO", f"Retomando {resume.task_id}: {resume.summary()}")
            if document_request or read_request or artifact_format or resume:
                res = {"kind": "new", "target": "", "task": said}
            else:
                res = from_hint(said, self.session, self._voice_hints.pop(said.strip(), None)) \
                    or resolve(said, self.session)
            self._emit_usage()
            lap("resolve")
            kind, target = res["kind"], res.get("target")
            turn["kind"] = kind
            if res.get("via") == "pending":
                self.session.clear_pending()
            if res["task"] != said or kind != "new":
                self._emit("resolved", {"said": said, "task": res["task"], "kind": kind,
                                        "target": target or ""})
                self._log("INFO", "MAESTRO", f"Entendido ({kind}): {res['task'][:120]}")
            task = res["task"]
            entry["resolved"] = task
            # Escopo de arquivos da conversa: "abra o relatorio" (sem caminho) pode usar a pasta que a pessoa
            # citou antes ou o arquivo que o app criou nesta conversa. Vale so nesta thread, ate o fim do _run.
            from core.file_contracts import CONVERSATION_ROOTS

            CONVERSATION_ROOTS.set(run.file_roots)

            # Pergunta que o resolvedor respondeu so com o resumo da conversa: com a conversa ligada, quem
            # responde e ela (historico inteiro + leitura de arquivos). Papo e confirmacao seguem sem modelo.
            chat_on = self._chat_enabled(dry_run, from_voice)
            if not (document_request or read_request or artifact_format) and self._answer_without_running(res, said, task, target, entry, turn, ledger, task_id, dry_run,
                                            from_voice, chat_on):
                entry.setdefault("route", "resposta")          # panorama do harness (core/panorama.py)
                return

            self._emit("phase", {"phase": "maestro", "msg": "Analisando intencao..."})
            # Memoria: o Maestro consulta rotas parecidas e as usa como
            # referencia no prompt (nunca como atalho).
            conversation = "" if self.session.empty else self.session.context_block()
            # Continuar no que esta aberto ("clica em X", "pausa o video", "volta"): o alvo ja
            # diz qual agente age; vai direto, sem a chamada do Maestro (~2,5 s por pedido)
            from agents.maestro import continue_plan, vault_plan
            from agents.extcode_agent import extcode_plan
            from core.existing_targets import existing_plan
            # Abrir o que ja existe (pasta ou site do projeto, subpasta, janela) nao passa pelo modelo:
            # cair num agente que so cria era o que fazia o agente de codigo criar um projeto novo.
            # "com o Claude" / "pelo Codex": o agente externo, na pasta citada ou no projeto da conversa
            # Acao no computador pedida "com o Claude Code / Codex" (ou pelo seletor do topo): os agentes de
            # codigo trabalham numa pasta de projeto; abrir programa ou site segue pelos agentes do computador
            ext_plan = extcode_plan(task, self.session)
            route_task = task
            if ext_plan and ext_plan.get("reroute"):
                self._log("INFO", "EXTCODE", ext_plan["note"])
                route_task, ext_plan = ext_plan["reroute"], None
                self._emit("resolved", {"said": said, "task": route_task, "kind": kind, "target": target or ""})
            # Planos aprendidos: pedido novo, sem depender da conversa, cujo molde ja deu certo varias vezes com o
            # mesmo plano -> executa o plano sem chamar o Maestro (core/learned_plans.py). Validado como um do modelo.
            from core.learned_plans import get_learned
            learnable = kind == "new" and res.get("via") != "pending" and not dry_run and resume is None
            from core.source_report import request as source_request
            source_report_request = artifact_format in ("pdf", "docx") and source_request(said) is not None
            artifact_plan = ({"analysis": "Produzir o artefato solicitado no formato " + artifact_format.upper(),
                              "subtasks": [{"agent": "DATA" if artifact_format == "xlsx" else "CODE",
                                            "task": said, "params": {}, "original_task": said}]}
                             if artifact_format and (not run.contract.sources or source_report_request) else None)
            resume_plan = ({"analysis": "Retomada de " + resume.task_id + ": " + resume.summary(),
                            "subtasks": [dict(sub) for sub in resume.subtasks], "fast_path": "retomada"}
                           if resume is not None else None)
            learned_workflow = get_learned().workflow_for(route_task) if learnable and not target else None
            from core.cognitive_runtime import component, route_plan
            selected_workflow = component('FILE', 'workflow') if learnable else None
            preferred_workflow_plan = None
            if selected_workflow and learned_workflow and selected_workflow['workflow_id'] == learned_workflow['id']:
                entry['rsi_workflow'] = selected_workflow['workflow_id']
                preferred_workflow_plan = learned_workflow['plan']
            rsi_route = route_plan(route_task) if kind == 'new' and not target else None
            plan = resume_plan or (resumable_reads.plan(read_request[1]) if read_request else None) \
                or (document_workbook.plan() if document_request else None) or ext_plan or artifact_plan \
                or preferred_workflow_plan or vault_plan(route_task) or rsi_route or existing_plan(route_task, self.session) \
                or continue_plan(route_task, kind, target, self.session) \
                or (learned_workflow['plan'] if learned_workflow is not None else None) \
                or (get_learned().plan_for(route_task) if learnable else None)
            if learned_workflow is not None and plan is not learned_workflow['plan']:
                learned_workflow = None
            # Sem atalho nem plano aprendido: a conversa responde (pergunta, analise, leitura de pastas) ou devolve
            # um pedido de acao para o Maestro. "continue" age no que esta aberto e segue direto para os agentes.
            if not plan and chat_on and not artifact_format and kind in ("new", "question"):
                # "abre o bloco de notas", "abre a pasta X", "pesquisa X no Google": sem modelo nenhum
                from agents.maestro import profile_plan, shortcut_open_plan
                plan = shortcut_open_plan(route_task, target or "")
                # Rota aplicada no Lab: o perfil decide o agente antes da conversa (que reescreveria o pedido)
                if not plan and kind == "new" and not target:
                    plan = profile_plan(route_task)
            handed_by_chat = False
            if not plan and chat_on and not artifact_format and kind in ("new", "question"):
                lap("resolve")
                # So pedido novo pode virar acao; pergunta/comentario a conversa apenas responde
                chat = self._run_chat(said, task, entry, spoken=from_voice, allow_actions=kind == "new")
                lap("maestro")
                if chat is not None and chat.kind == "cancelled":
                    self._emit("cancelled", {"msg": "Cancelado."})
                    turn["recorded"] = not chat.text
                    turn["kind"], turn["summary"] = "question", chat.text
                    return
                if chat is not None and chat.kind == "failed":
                    self._emit("error", {"msg": chat.text})
                    entry["error"] = chat.text[:300]
                    turn["kind"] = "question"
                    return
                if chat is None and kind == "question":
                    # Conversa indisponivel numa pergunta/comentario: fica a resposta do resolvedor. Nunca cai no
                    # Maestro, que poderia transformar "legal, ficou bom" em tarefa (regra da main).
                    answer = res.get("answer") or "Não consegui responder agora. Pode tentar de novo?"
                    self._emit("answer", {"msg": answer, "run_id": self._tls.run_id})
                    turn["kind"], turn["summary"] = "question", answer
                    entry["success"] = bool(res.get("answer"))
                    return
                if chat is not None and chat.kind == "answer":
                    entry["route"] = "conversa"
                    self._emit("answer", {"msg": chat.text, "run_id": self._tls.run_id})
                    turn["kind"] = "question"
                    turn["summary"] = chat.text
                    entry["success"] = bool(chat.text)
                    if not chat.text:
                        entry["error"] = "conversa sem resposta"
                    return
                if chat is not None and chat.kind == "act":
                    route_task = chat.task
                    # O molde aprendido e da FALA da pessoa; o pedido reescrito pela conversa nao vira molde
                    learnable = False
                    handed_by_chat = True
                    self._log("INFO", "CHAT", f"Pedido de ação: {route_task[:160]}")
                    self._emit("resolved", {"said": said, "task": route_task, "kind": kind, "target": target or ""})
                    entry["resolved"] = route_task
                    # Abrir arquivo/pasta pelo caminho exato: plano pronto, conferido pelo escopo de leitura
                    plan = chat.plan or vault_plan(route_task) or existing_plan(route_task, self.session)
                    from core.coding_agents import tool_in
                    if not plan and tool_in(said):
                        handed = extcode_plan(route_task, self.session)
                        plan = handed if handed and not handed.get("reroute") else None
            if not plan:
                from core.panorama import activity
                activity("planning", agent="MAESTRO", status="started")
                plan = self.maestro.analyze(route_task, conversation=conversation, continue_in=target or "")
            if plan.get("learned_key"):
                self._log("INFO", "MAESTRO", plan.get("analysis", "Plano aprendido"))
            # Por onde o pedido passou: o panorama do harness mostra ao vivo e soma o trafego no historico
            from core.panorama import route_of
            entry["route"] = route_of(plan, handed_by_chat)
            # Copia do plano como saiu do planejador (a execucao acrescenta alvos de continuacao aos params)
            import copy as _copy
            learn_source = _copy.deepcopy(plan) if learnable else None
            self._emit_usage()
            lap("maestro")
            maestro_skills = self._brain.last_skills.pop("MAESTRO", [])
            if maestro_skills:
                self._log("INFO", "MAESTRO", "Skills aplicadas: " + ", ".join(maestro_skills))
                entry.setdefault("agent_skills", {})["MAESTRO"] = maestro_skills

            if plan.get("needs_clarification"):
                question = plan.get("question", "Tarefa ambigua — pode dar mais detalhes?")
                # A resposta do usuario continua ESTE pedido (sem redigitar tudo)
                self.session.set_pending(question, task, target)
                self._emit("error", {"msg": question, "kind": "clarification"})
                entry["error"] = "clarification_required"
                turn["recorded"] = True     # a resposta continua o pedido (pending)
                return

            if plan.get("limitation"):
                # Pedido que o sistema nao cumpre como foi feito (ex.: letra
                # de musica protegida). Aviso honesto em vez de substituto.
                self._emit("error", {"msg": plan.get("message", ""), "kind": "limitation"})
                entry["error"] = "limitation: " + plan.get("message", "")
                return

            if plan.get("error"):
                if plan.get("rejected_plan") and not dry_run:
                    brain_plan = self._brain.write_plan(task, plan["rejected_plan"])
                self._emit("error", {"msg": plan.get("message", "Erro do Maestro.")})
                entry["error"] = plan.get("message", "maestro_error")
                return

            # Revisar o plano antes de agir (Configuracoes): so pedidos digitados — na voz a
            # confirmacao falada ja cumpre esse papel. Atalhos sem IA (abrir app) nao esperam.
            skipped_steps: set = set()
            from core.user_settings import load as _settings
            if (_settings().get("plan_review") and not dry_run and not from_voice
                    and plan.get("fast_path") != "abrir"):
                with self._lock:
                    if self._cancel_event.is_set():
                        return
                    self._plan_gate.clear()
                    self._plan_ok = False
                    self._plan_skip = set()
                    self._plan_token = secrets.token_hex(16)
                self._emit("plan_review", {"token": self._plan_token, "plan": {
                    "summary": plan.get("analysis", ""),
                    "steps": [f"[{s.get('agent', '')}] {s.get('task', '')}" for s in plan.get("subtasks", [])]}})
                self._log("INFO", "MAESTRO", "Aguardando aprovação do plano")
                from core.phase_timing import measure
                with measure("user_wait"):
                    approved = self._plan_gate.wait(180) and self._plan_ok
                with self._lock:
                    self._plan_token = ""
                    skipped_steps = {n for n in self._plan_skip if n <= len(plan.get("subtasks", []))}
                # Pular todos os passos = nao executar nada
                if approved and skipped_steps and len(skipped_steps) >= len(plan.get("subtasks", [])):
                    approved = False
                if not approved or not self._alive():
                    self._emit("cancelled", {"msg": "Plano não aprovado."})
                    entry["error"] = "plano não aprovado"
                    turn["recorded"] = True
                    return

            # Plano proposto e validado vai para o segundo cerebro antes de
            # executar; cada agente anexa seus passos e a validacao.
            # Simulacao nao deixa rastro no segundo cerebro (o plano simulado viraria referencia)
            brain_plan = None if dry_run else self._brain.write_plan(task, plan)

            subtasks = plan.get("subtasks", [])
            skipped = set(skipped_steps)
            turn["content"] = turn_content(subtasks, task)
            entry["subtasks"] = [
                {"agent": s.get("agent", ""), "task": s.get("task", "")}
                for s in subtasks
            ]
            entry["skills"] = plan.get("skills", [])

            self._emit("plan_ready", {"plan": {
                "task_summary": plan.get("analysis", ""),
                "route": entry.get("route", ""),
                "steps": [
                    {
                        "step": i + 1,
                        "description": f"[{s['agent']}] {s['task']}",
                        "action": s["agent"],
                    }
                    for i, s in enumerate(subtasks)
                ],
                "skills": plan.get("skills", []),
            }})

            self._ledger_call(ledger.plan, task_id, [f"[{s['agent']}] {s['task']}" for s in subtasks])
            from core.conventional_resume import record_graph
            self._ledger_call(record_graph, ledger, task_id, subtasks)
            if resume is not None:
                skipped |= set(resume.skipped)
                skipped_steps |= set(resume.skipped)
            if read_request:
                if skipped_steps or dry_run:
                    entry["error"] = "Leitura retomável requer a aprovação do lote completo."
                    self._emit("error", {"msg": entry["error"]})
                    return
                def read_checkpoint_ready(token):
                    self._emit("phase", {"msg": f"Para retomar: /retomar-leitura {token} seguido do pedido original.",
                                         "run_id": self._tls.run_id})
                    entry["read_resume_token"] = token
                    history_store.append({**entry, "status": "checkpoint_ready"}, durable=True)
                answer = resumable_reads.execute(run, ledger, read_request, session=self.session.id,
                                                 notify=read_checkpoint_ready,
                                                 per_agent=self._config.get("execution.per_agent_quota", {}))
                entry["success"] = True
                turn["summary"] = "Leituras integrais conferidas."
                self._emit("answer", {"msg": answer, "run_id": self._tls.run_id})
                return
            if document_request:
                if skipped_steps or dry_run:
                    entry["error"] = "Planilha não criada: a execução requer as duas etapas aprovadas."
                    self._emit("error", {"msg": entry["error"]})
                    return
                source, resume = document_request
                def checkpoint_ready(token):
                    entry["document_resume_token"] = token
                    history_store.append({**entry, "status": "checkpoint_ready"}, durable=True)
                    self._emit("phase", {"msg": f"Checkpoint do documento: {token}", "run_id": self._tls.run_id})
                report = document_workbook.execute(run, ledger, source, session=self.session.id,
                                                   resume=resume, notify=checkpoint_ready)
                entry.update(success=True, evidence_level=report["evidence_level"], artifacts=report["artifacts"])
                turn["summary"] = "Planilha de contagens conferida: " + report["artifacts"]["files"][0]
                self._emit("answer", {"msg": turn["summary"], "run_id": self._tls.run_id})
                return
            self.capture.clear_records()
            step_n = 0
            ctx_mgr = self._ContextManager()
            cont_target = self.session.target(target)
            cont_used = False
            from core.composed_runtime import GraphStopped, Stage, StageOutcome, execute_graph
            runtime = run.runtime
            objective_replan = self._config.get("execution.objective_replan", True) is True
            self.engine._target_hwnd = None
            entry["runtime"] = {"coordinator": "execute_graph"}
            halted = False
            workflow_steps = {}

            def on_node_state(node, state):
                nonlocal all_success, halted
                self._ledger_call(ledger.checkpoint, task_id, node.id, node.dependency, state,
                                  predecessors=node.predecessors if len(node.predecessors) > 1 else ())
                if state == "skipped" and subtasks[node.id - 1].get("removed"):
                    self._log("INFO", "MAESTRO", f"Subtarefa {node.id} removida pelo ajuste do plano.")
                elif state == "skipped":
                    skipped.add(node.id)
                    self._log("INFO", "MAESTRO", f"Subtarefa {node.id} pulada pela revisão.")
                elif state == "blocked":
                    all_success = False
                    self._log("WARN", "MAESTRO", f"Subtarefa {node.id} bloqueada por dependência.")
                elif state == "halted":
                    halted = True

            def execute_subtask(si):
                nonlocal all_success, cont_used, step_n
                node = run.schedule.nodes[si]
                subtask = ctx_mgr.prepare_subtask(subtasks[si], si)

                agent_name = subtask.get("agent", "").upper()
                agent = self.agents.get(agent_name)
                if not agent:
                    all_success = False
                    self._log("WARN", "MAESTRO",
                              f"Agente desconhecido: {agent_name}")
                    # Sem isto a tarefa falhava com erro vazio e a resposta não dizia o motivo
                    entry["error"] = entry.get("error") or f"O agente {agent_name or '(vazio)'} não está disponível nesta execução."
                    return StageOutcome.FAILED

                subtask_params = dict(subtask.get("params", {}) or {})
                # Continuation capabilities are owned by Session, never supplied by the model.
                subtask_params.pop('continue', None)
                subtask['params'] = subtask_params
                # Continuacao: entrega ao agente o alvo ja aberto (aba, janela, projeto)
                from core.routing import continue_target_for
                tgt, why = continue_target_for(self.session, agent_name, subtask_params, target,
                                               task, cont_used)
                if tgt:
                    subtask_params["continue"] = tgt
                    subtask["params"] = subtask_params
                    cont_used = cont_used or why == "resolver"
                    self._log("INFO", agent_name, f"Continuando em: {tgt.get('key') or tgt['type']} ({why})")
                turn["agents"].append(agent_name)
                agent_task = subtask.get("task", "")
                # Versao original (do usuario) — usada por agentes que precisam
                # do tema puro (CodeAgent: topic + theme leak). O Maestro
                # garante via `setdefault` no analyze(). Fallback para `task`.
                original_task = subtask.get("original_task", agent_task)
                dep = subtask.get("depends_on")

                from core.panorama import activity
                activity("transmission", agent=agent_name, status="completed")
                self._emit("phase", {"phase": "agent", "msg": f"{agent_name} Agent..."})
                self._log("INFO", agent_name, f"Iniciando: {agent_task[:80]}")

                legacy_ctx = self._dependency_context(ctx_mgr, dep)

                if agent_name == "CODE" and document_parent:
                    # Revisão de documento: a versão anterior entra como DADO de contexto, nunca como instrução
                    try:
                        from core.document_artifact import load_manifest
                        legacy_ctx = {**(legacy_ctx or {}), "documento_anterior": load_manifest(
                            document_parent, self.session.id)}
                    except (ValueError, OSError):
                        document_parent_missing.append(document_parent)

                workflow_args = {'workflow': learned_workflow} if learned_workflow is not None else {}
                agent_plan = self._agent_plan(agent, agent_name, agent_task, original_task, subtask_params, legacy_ctx,
                                              **workflow_args)
                if objective_replan:
                    agent_plan = self._recover_plan(run, node, agent, agent_name, agent_plan, agent_task,
                                                    original_task, subtask_params, legacy_ctx, ledger, task_id)
                self._emit_usage()
                lap("agent_plan")

                # Rastro dos 3 subagentes do agente (entender/montar/conferir)
                sub_traces = agent_plan.get("subagents") or []
                if sub_traces:
                    from agents.subagents import summarize
                    self._log("INFO", agent_name, "Subagentes: " + summarize(sub_traces))

                if agent_plan.get("error") or not agent_plan.get("steps"):
                    # Plano vazio/falho = subtask nao executada. Antes isso
                    # nao marcava falha e a tarefa ia para a memoria como
                    # "sucesso".
                    all_success = False
                    why = agent_plan.get('error') or agent_plan.get('reason') or 'sem steps'
                    self._log("ERROR", agent_name, f"Plano falhou: {why}")
                    if not entry.get("error"):
                        entry["error"] = f"O agente {agent_name} não montou o plano: {why}"[:300]
                    return StageOutcome.FAILED

                agent_steps = agent_plan.get("steps", [])

                # O agente propoe; o Maestro valida os passos contra as
                # politicas antes de qualquer acao no computador.
                from core.plan_validator import validate_steps
                step_check = validate_steps(agent_name, subtask, agent_steps, task)
                coverage_error = (run.contract.step_coverage_error(agent_name, agent_steps)
                                  or run.artifact_source_error(agent_name, agent_steps)) if step_check.approved else ""
                if coverage_error:
                    all_success = False
                    entry["error"] = coverage_error
                    self._emit("error", {"msg": coverage_error})
                    return StageOutcome.HALTED
                used_skills = self._brain.last_skills.pop(agent_name, [])
                if used_skills:
                    self._log("INFO", agent_name, "Skills aplicadas: " + ", ".join(used_skills))
                    entry.setdefault("agent_skills", {})[agent_name] = used_skills
                self._brain.append_agent_plan(brain_plan, agent_name, subtask,
                                              agent_steps, step_check, sub_traces)
                if not step_check.approved:
                    all_success = False
                    self._log("WARN", "MAESTRO",
                              f"Passos do agente {agent_name} reprovados: {step_check.summary()}")
                    # O motivo real vai para a resposta: antes saia "nao veio detalhe do motivo"
                    if not entry.get("error"):
                        entry["error"] = f"Política recusou os passos ({agent_name}): {step_check.summary()}"[:300]
                    if hasattr(agent, "report_result") and not dry_run:
                        agent.report_result({"task": agent_task}, False)
                    return StageOutcome.FAILED

                from copy import deepcopy
                workflow_steps[node.id] = deepcopy(agent_steps)

                sub_results = []
                verified_text = []
                sub_ok = True
                is_desktop = agent_name == "DESKTOP"
                ws_snapshot = dict(self.engine.workspace)
                self._arm_engine(run, agent_name, said, task_id, ledger, from_voice, dry_run,
                                 document_parent if not document_parent_missing else None, lambda: step_n)

                from core.node_progress import record_contract, record_receipt, restore_step, steps_digest
                from core.task_ledger import LedgerUnavailable
                prefix = resume.prefixes.get(node.id) if resume else None
                if prefix and steps_digest(agent_steps) != prefix['digest']:
                    raise LedgerUnavailable('O plano do agente mudou; retomada do prefixo bloqueada.')
                checkpoint_steps = (not dry_run and ledger.enabled and agent_name == 'FILE'
                                    and any(step.get('action') in ('create_folder', 'copy_file', 'move_file')
                                            for step in agent_steps))
                if checkpoint_steps:
                    record_contract(ledger, task_id, node.id, agent_steps, self.session.id, agent_name)
                if not dry_run and ledger.enabled and any(step.get('action') in ('uia_type', 'close_app') for step in agent_steps):
                    ledger._write(task_id, {'type': 'note', 'kind': 'node_action_contract', 'node': node.id,
                        'actions': [step.get('action', '') for step in agent_steps]}, required=True)
                for j, step in enumerate(agent_steps):
                    if not self._alive():
                        self._emit("cancelled", {"msg": "Cancelado."})
                        return StageOutcome.HALTED
                    step_n += 1
                    action = step.get("action", "")
                    params = step.get("params", {})
                    desc = step.get("description", "")
                    start_time = time.time()

                    self._emit("step_start", {
                        "agent": agent_name,
                        "step": step_n,
                        "total": step_n + len(agent_steps) - j - 1,
                        "desc": f"[{agent_name}] {desc}",
                        "action": action,
                        "progress": round(si / max(1, len(subtasks)) * 100),
                    })

                    self._ledger_call(ledger.step_started, task_id, step_n, agent_name, action, params, desc,
                                      node=node.id)
                    def dispatch(arguments):
                        if prefix and j < len(prefix['receipts']):
                            return restore_step(prefix, agent_steps, j + 1)
                        return self.engine.execute(action, arguments, dry_run=dry_run)

                    from core.action_policy import authorize
                    review_step = getattr(agent, "review_step", None)

                    def review(effective, observed):
                        if callable(review_step) and observed.get("status") not in (
                            "needs_confirmation", "action_limit", "timeout", "cancelled", "uncertain", "partial", "budget_limit"
                        ):
                            return review_step({**step, "params": effective}, observed)
                        return observed

                    from core.phase_timing import timed
                    run.observation_cursor = (step_n, node.id, self.session.id)
                    result = timed("tool")(run.execute_step)(
                        agent_name, action, params, dispatch, retry=action in RETRY_ACTIONS,
                        adaptive=objective_replan, phase_iv=not objective_replan,
                        authorize_patch=lambda updated: not authorize(agent_name, said, action, updated),
                        allow_directory=lambda path: not authorize("FILE", said, "list_files", {"path": path}),
                        on_patch=lambda patch: self._ledger_call(ledger.note, task_id, "replan", step=step_n,
                                                               strategy=patch.strategy, observation=patch.observation),
                        before_retry=lambda: self._ledger_call(ledger.step_retry, task_id, step_n, action),
                        review=review)
                    entry["runtime"].update(actions=runtime.actions, retries=runtime.retries,
                                            recovered=runtime.recovered, replans=runtime.replans)
                    from core.panorama import activity
                    result["graph_node"] = node.id     # fora do recibo; permite separar falha substituída por patch
                    all_records.append(result)
                    outcome = result["outcome"]
                    activity("verification", agent=agent_name, action=action,
                             status=outcome if outcome in ("verified", "observed") else "uncertain" if outcome in ("uncertain", "partial")
                             else "blocked" if result.get("status") in ("rejected", "needs_confirmation")
                             else "completed" if result.get("success") and outcome != "false_success" else "failed")
                    if result.get("false_success"):
                        entry["runtime"]["false_successes"] = entry["runtime"].get("false_successes", 0) + 1
                        self._log("WARN", agent_name, f"Conferência independente divergiu: {action}")
                    if checkpoint_steps:
                        record_receipt(ledger, task_id, node.id, j + 1, step_n, agent_steps, result)
                    self._ledger_call(ledger.step_finished, task_id, step_n, action, result)

                    self._absorb_step_artifacts(result, entry, si, agent_name)

                    if result.get("status") in ("needs_confirmation", "action_limit", "timeout", "cancelled",
                                                "uncertain", "partial", "budget_limit"):
                        entry["error"] = ("Leitura parcial. O arquivo ultrapassa 5.000 caracteres."
                                          if action == "read_file" and result.get("complete") is False
                                          else (result.get("independent_check") or {}).get("observed") or result["result"])
                        self._emit("error", {"msg": entry["error"]})
                        return StageOutcome.HALTED

                    # frase final do piloto; so vale se ele foi o ULTIMO passo do pedido
                    turn["say"] = getattr(self.engine, "last_say", "") or ""

                    if not result.get("success", True):
                        all_success = False
                        sub_ok = False
                        self._log("WARN", agent_name,
                                  f"Step falhou: {action}",
                                  {"error": result.get("error", "")})
                    else:
                        self._log("INFO", agent_name, f"OK: {action}")

                    self._audit_step(agent_name, action, params, result, start_time, entry)

                    sub_results.append(result.get("result", ""))
                    if action == "read_file" and result.get("verified") is True and isinstance(result.get("result"), str):
                        verified_text.append(result["result"])

                    self._report_step_done(result, agent_name, action, desc, step_n,
                                           total=step_n + len(agent_steps) - j - 1,
                                           progress=round((si + 1) / max(1, len(subtasks)) * 100),
                                           capture=not dry_run and not is_desktop)
                    if not result.get("success", False):
                        break  # subsequent actions may require the failed click/open/type
                    time.sleep(0.05)
                lap("steps")
                if not dry_run and hasattr(agent, "report_result"):
                    agent.report_result({"task": agent_task}, sub_ok)

                if not dry_run:
                    self._absorb_extraction(ctx_mgr, si, node.id, agent_name, subtask_params, sub_results,
                                            verified_text, ws_snapshot, entry, turn, sub_ok, ledger, task_id)

                return None if sub_ok else StageOutcome.FAILED

            stage_for = lambda i: Stage((lambda _, index=i: execute_subtask(index),))
            # Versões (G7): revisão em continuação vira versão N+1 do último documento do mesmo formato
            from core.document_artifact import revision_parent
            document_parent = (revision_parent(said, self.session, run.contract.expected)
                               if run.contract.intent == "deliver_artifact" and not dry_run else None)
            document_parent_missing = []
            if document_parent:
                entry["document_parent"] = document_parent
                self._log("INFO", "CODE", "Revisão do documento anterior: nova versão")
            stages = [stage_for(i) for i in range(len(subtasks))]
            patcher = getattr(run, "graph_patcher", None)
            run.allowed_agents = set(self.agents)
            superseded = set()                       # falhas que um patch aceito substituiu por alternativa

            def on_patch(patch, removed):
                # Patch aceito ou recusado fica no ledger com razão; o plano exibido acompanha a versão nova
                if patch is None:
                    self._ledger_call(ledger.note, task_id, "graph_patch_rejected", reason=str(removed)[:300])
                    self._log("WARN", "MAESTRO", "Mudança de plano recusada: " + str(removed)[:200])
                    return
                superseded.update(run.schedule.finished - run.schedule.succeeded)
                from core.conventional_resume import record_graph
                self._ledger_call(record_graph, ledger, task_id, subtasks)
                self._ledger_call(ledger.note, task_id, "graph_patch", reason=patch.reason[:300],
                                  evidence=patch.evidence[:300], ops=patch.ops, removed=removed,
                                  nodes=len(subtasks))
                entry["subtasks"] = [{"agent": s.get("agent"), "task": s.get("task"),
                                      **({"removed": True} if s.get("removed") else {})} for s in subtasks]
                entry["runtime"]["graph_patches"] = entry["runtime"].get("graph_patches", 0) + 1
                self._emit("plan_patched", {"reason": patch.reason, "ops": patch.ops, "run_id": self._tls.run_id})
                self._log("INFO", "MAESTRO", "Plano ajustado: " + patch.reason[:200])
            try:
                if not isinstance(subtasks, list):
                    subtasks = list(subtasks)
                from contextlib import nullcontext
                from core.conventional_resume import claim
                with (claim(ledger, resume, task_id) if resume is not None else nullcontext()) as fence:
                    if fence is not None:
                        run.prior_done, run.fence = set(resume.done), fence.check
                        for event in ledger.events(resume.task_id, strict=True):
                            if (event.get('type') == 'note' and event.get('kind') == 'node_output'
                                    and (event.get('payload') or {}).get('node') in resume.done):
                                ctx_mgr.restore_output(event, session=self.session.id, rehydrate=True)
                    execute_graph(run, subtasks, stages, skipped=skipped, on_state=on_node_state,
                                  allow_incomplete=True, patcher=patcher if not skipped else None,
                                  stage_for=stage_for, on_patch=on_patch)
            except GraphStopped as error:
                if error.reason == "cancelled":
                    self._emit("cancelled", {"msg": "Cancelado."})
                else:
                    entry.update(status=error.reason, error=str(error))
                    self._emit("error", {"msg": entry["error"]})
                return
            if halted:
                return
            if (run.contract.intent == "deliver_artifact" and run.contract.destination and not dry_run
                    and entry.get("artifacts", {}).get("documents") and not run.interrupted()):
                # Entrega no destino pedido: efeito próprio, com intenção durável e prova por SHA-256
                from core.artifact_export import deliver
                try:
                    run.exported = deliver(run, entry["artifacts"], ledger=ledger, task_id=task_id,
                                           should_stop=lambda: not self._alive())
                    if run.exported:
                        entry["artifacts"]["exported"] = run.exported
                        self._log("INFO", "CODE", "Entregue em " + ", ".join(p["path"] for p in run.exported))
                except Exception as export_error:      # recusa ou falha: o arquivo segue na conversa
                    entry["export_error"] = str(export_error)[:300]
                    self._log("WARN", "CODE", "Entrega no destino não comprovada: " + entry["export_error"])
            if not all_success and superseded and run.schedule is not None:
                # Recuperação por patch: só vale se TODO nó vivo (não removido, não substituído) terminou bem.
                # Bloqueio, falha nova ou nó pulado mantêm a falha. A verificação do objetivo continua decidindo.
                live = [i for i, sub in enumerate(subtasks, 1) if not sub.get("removed") and i not in superseded]
                if live and set(live) <= run.schedule.succeeded and not skipped:
                    all_success = True
                    entry["recovered_by_patch"] = sorted(superseded)
                    run.superseded = set(superseded)
                    entry["recovered_error"] = entry.pop("error", None)
                    self._ledger_call(ledger.note, task_id, "graph_recovered", superseded=sorted(superseded))
                    self._log("INFO", "MAESTRO", "Falha contornada pelo plano ajustado.")

            # Restaura browser SO no final
            if getattr(self.engine, "vision", None):
                try:
                    self.engine.vision.restore_browser()
                except Exception:
                    pass

            self._learn_from_run(task, subtasks, run, entry, all_success=all_success, skipped=bool(skipped_steps),
                                 learn_source=learn_source, records=all_records, task_id=task_id,
                                 goal_verified=all_success and not skipped_steps and assess(run, True).goal_verified,
                                 workflow_steps=workflow_steps, workflow=learned_workflow)

            # NB: o registro de execucoes vive em desktop/history_store.py
            # (gravado no finally desta funcao). Aprendizado de rotas vive
            # em memory/workflow_store v6.

            self._emit("task_done", {
                "msg": "Execucao concluida." if all_success else "Execucao concluida com falhas.",
                "success": all_success,
                **asdict(assess(run, all_success, skipped=bool(skipped_steps))),
                "steps": step_n,
                "dry_run": dry_run,
                "skills": plan.get("skills", []),
                "context_summary": ctx_mgr.summary(),
            })
            self._log("INFO", "SYSTEM",
                      f"Execucao concluida em {step_n} step(s).")

            if gen_report and not dry_run:
                self._emit("phase", {"phase": "reporting",
                                   "msg": "Gerando relatorio..."})
                report = self.narrator.generate_report(
                    task, all_records, self.capture.get_captures_as_base64(3)
                )
                self._emit("report_ready", {"report": report})

            entry["success"] = all_success
            if not all_success:
                # Falhou depois de um efeito ja confirmado (envio, pagamento): a resposta avisa, senao a pessoa
                # repete o pedido e o efeito sai duas vezes
                from core.action_risk import effects_note
                done = getattr(self.engine, "effects_done_in", lambda _s: [])(task_id)
                if isinstance(done, list) and done:
                    entry["effects_done"] = done
                    entry["effects_note"] = effects_note(done)
            if not all_success and not entry.get("error"):
                # O que falhou DE VERDADE (para a tela e para a resposta nao chutar a causa)
                bad = [f"{r.get('action', '')}: {str(r.get('result', ''))[:140]}"
                       for r in all_records if not r.get("success", True)]
                if bad:
                    entry["error"] = "Passo que falhou — " + " | ".join(bad[:2])

        except Exception as e:
            tb = traceback.format_exc()
            # O traceback (caminhos, nomes internos) fica só no registro local; a tela recebe uma frase útil
            self._emit("error", {"msg": user_error(e)})
            self._log("ERROR", "SYSTEM", f"Excecao: {type(e).__name__}: {e}", {"trace": tb})
            entry["error"] = user_error(e)
        finally:
            try:
                if self._cancel_event.is_set():
                    idle = getattr(self, "_watchdog_fired", None) == self._tls.run_id
                    entry.update(success=False, status="cancelled",
                                 error="parado: a tarefa ficou sem avançar" if idle else "cancelado pelo usuario")
                outcome = assess(run, entry.get("success"), skipped=bool(skipped_steps), stop_reason=entry.get("status"))
                entry.update(asdict(outcome))
                if run.contract.intent == "deliver_artifact" and outcome.success:
                    names = [os.path.basename(path) for path in entry.get("artifacts", {}).get("files", [])]
                    entry["artifact_delivery_summary"] = "Arquivos gerados e conferidos: " + ", ".join(names)
                if run.contract.intent == "deliver_artifact" and not outcome.success:
                    message = ("O objetivo solicitado em " + run.contract.expected.upper()
                               + " não foi integralmente verificado. " + str(entry.get("error") or "Há requisitos pendentes."))
                    entry["artifact_delivery_error"] = message
                    if run.contract.destination and entry.get("artifacts", {}).get("files"):
                        entry["artifact_delivery_error"] = ("O arquivo está disponível na conversa. A gravação no destino solicitado ainda não foi comprovada. "
                                                             + str(entry.get("export_error") or entry.get("error") or "")).strip()
                    turn["summary"] = message
                # Conversa: este pedido vira contexto do proximo (mesmo se falhou) e ja fica gravado
                reply_target = (None, None)
                if not turn["recorded"]:
                    try:
                        reply_target = self._record_turn(said, task, turn, entry)
                    except Exception as sess_err:
                        print(f"  [Sessao] Falhou ao registrar: {sess_err}")
                entry["ended_at"] = datetime.now().isoformat(timespec="seconds")
                entry["duration_ms"] = int((time.time() - task_start) * 1000)
                clock = getattr(self._tls, "phase_clock", None)
                if clock is not None:
                    # C6: onde o tempo foi (exclusivo por fase), no histórico e no ledger
                    entry["phases_ms"] = clock.snapshot()
                    self._ledger_call(ledger.note, task_id, "phase_timing", **entry["phases_ms"])
                try:
                    from core.run_telemetry import summarize
                    entry.update(summarize(run))     # G1: requisito -> nó -> evidência; recusas por categoria
                except Exception as exc:
                    entry["telemetry_error"] = type(exc).__name__     # ausência de telemetria fica registrada
                    self._log("WARN", "MAESTRO", f"Telemetria da execução não resumida: {type(exc).__name__}")
                self._ledger_call(ledger.finish, task_id,
                                  "cancelled" if entry.get("status") == "cancelled"
                                  else "completed" if entry.get("success") else "failed",
                                  verified=entry["verified"], outcome=outcome, error=entry.get("error"))
                # Metricas REAIS desta execucao (delta do AIClient)
                entry["metrics"] = self._metrics_delta(
                    metrics_before, self._ai_client.metrics)
                try:
                    trace = getattr(self._tls, "cognitive_trace", None)
                    if trace is not None:
                        entry["cognitive"] = list(trace.events)
                        entry["cognitive_dropped"] = trace.dropped
                    history_store.append(entry)
                    self._emit("history_changed", {"entry": entry})
                except Exception as hist_err:
                    print(f"  [History] Falhou ao gravar: {hist_err}")
                # A resposta ao usuario sai primeiro (em segundo plano); gravar no
                # Obsidian nao atrasa o "Pronto" na tela nem na voz.
                if not turn["recorded"]:
                    self._after_turn(said, task, turn, entry, *reply_target)
                # Segundo cerebro: plano vira "executado"/"falhou" e a execucao
                # entra em 40 Execucoes/Sucesso ou Falhas (consulta futura).
                if not str(entry.get("error") or "").startswith(("clarification", "limitation")):
                    try:
                        self._brain.finish(brain_plan, entry, all_records, run=run)
                    except Exception as brain_err:
                        print(f"  [Brain] Falhou ao registrar: {brain_err}")

            finally:
                with self._lock:
                    if self._is_current():
                        self.state["running"] = False
                self._emit("execution_finished", {"run_id": entry.get("run_id"), "success": entry.get("success", False),
                                                  "verified": entry.get("verified", False), "goal_verified": entry.get("goal_verified", False),
                                                  "outcome": entry.get("outcome"), "status": entry.get("status", "finished")})
