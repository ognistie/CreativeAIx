"""Estado compartilhado da tarefa, do planejamento ao último resultado."""
from dataclasses import dataclass, field
from copy import deepcopy
from time import monotonic
from typing import Callable
import re
import stat
from urllib.parse import urlsplit

from core.lab_budget import Budget
from core.lab_budget import RequestLimit, budget_scope
from core.step_runtime import StepRuntime
from core.task_schedule import TaskSchedule
from core.verification import EvidenceLevel, apply_independent_check, classify, evidence_level, file_identity


@dataclass(frozen=True)
class PlanPatch:
    """Substitui parâmetros de um único passo ainda não concluído."""
    strategy: str
    observation: str
    changes: tuple[tuple[str, str | int], ...]


def _requested_url(goal: str) -> str:
    URLs = {value.rstrip(".,;!?)]") for value in re.findall(r'https?://[^\s<>"\']+', goal, re.I)}
    if len(URLs) != 1:
        return ""
    raw = URLs.pop()
    try:
        url = urlsplit(raw)
        return raw if url.hostname and url.username is None and url.password is None else ""
    except ValueError:
        return ""


@dataclass
class RunContext:
    goal: str
    cancelled: Callable[[], bool]
    deadline: float | None = None
    budget: Budget | None = None
    max_actions: int = 100
    dry_run: bool = False
    file_roots: tuple[str, ...] = ()
    evidence: list[dict] = field(default_factory=list)
    schedule: TaskSchedule | None = None
    ledger: object = None
    task_id: str = ""
    recovery_count: int = field(default=0, init=False)
    verified_read_batch: bool = field(default=False, init=False)
    journal: object = field(default=None, init=False)
    document_goal: object = field(default=None, init=False)
    document_reconciled: bool = field(default=False, init=False)
    read_replanner: Callable | None = None
    graph_replanner: Callable | None = None
    graph_patcher: Callable | None = None         # GraphPatch (C1): proposta após falha observada de nó
    allowed_agents: tuple = ()
    superseded: set = field(default_factory=set)
    prior_done: set = field(default_factory=set)  # retomada (C2): efeitos comprovados na tarefa interrompida
    fence: Callable | None = None
    effect_observer: object = None  # adaptador do host; nunca fornecido pelo plano
    observation_cursor: tuple | None = None  # passo, nó, sessão atribuídos pelo host
    exported: list = field(default_factory=list)  # G7: provas de entrega no destino pedido (core/artifact_export)                  # retomada (C2): confere a época da lease antes de cada nó  # nós com falha substituída por patch aceito (core/goal.assess)
    pending_replanner: Callable | None = None
    runtime: StepRuntime = field(init=False)
    _original_goal: str = field(init=False, repr=False)

    @property
    def contract(self):
        return self._contract

    def __post_init__(self):
        from core.goal import Goal
        self._contract = Goal.parse(self.goal, self.file_roots)
        self._receipts = []
        self._original_goal = self.goal
        if self.deadline is None and self.budget is not None:
            self.deadline = self.budget.deadline
        self.runtime = StepRuntime(self.max_actions, self.deadline, self.cancelled)

    def interrupted(self) -> bool:
        if self.fence is not None:
            from core.task_ledger import LedgerUnavailable
            try:
                self.fence()
            except (LedgerUnavailable, OSError):
                return True
        return self.cancelled() or (self.deadline is not None and monotonic() >= self.deadline)

    def make_schedule(self, subtasks, skipped):
        self.schedule = TaskSchedule(subtasks, skipped)
        for node_id in self.prior_done:
            self.schedule.mark_prior(node_id)
        return self.schedule

    def bind_budget_journal(self, root, per_agent=None, *, persist_deadline=True, actions_limit=None):
        from math import ceil
        from time import time
        from core.budget_journal import BudgetJournal, Quota

        model = self.budget
        total = Quota(self.max_actions if actions_limit is None else actions_limit, model.calls_limit if model else 0,
                      model.tokens_limit if model else 0, ceil(model.usd * 1_000_000) if model else 0)
        # Cada agente pode executar um fluxo completo. A soma continua limitada pela tarefa.
        caps = per_agent or {}
        def limit(name, maximum):
            value = caps.get(name, maximum)
            if type(value) is not int or value < 0:
                raise ValueError(f"Limite por agente inválido: {name}")
            return min(value, maximum)

        child = Quota(limit("actions", total.actions), limit("calls", total.calls),
                      limit("tokens", total.tokens), limit("micros", total.micros))
        expiry = time() + max(0, self.deadline - monotonic()) if persist_deadline and self.deadline is not None else None
        self.journal = BudgetJournal(root / "reservas.sqlite3", self.task_id, total, child, expires=expiry)
        if model:
            model.journal = self.journal

    def recover_pending_plan(self, node, agent, failed_plan):
        """Tenta uma estratégia local para uma etapa que ainda não despachou ações."""
        from core.task_schedule import Availability

        if (self.dry_run or self.runtime.stop_reason() or self.recovery_count >= 2
                or (self.budget and self.budget.stop) or self.schedule is None
                or self.schedule.availability(node) is not Availability.READY
                or failed_plan.get("steps") or failed_plan.get("planning_failure") != "decode"):
            return None
        if len(self.schedule.nodes) != 1:
            return None
        from core.action_policy import authorize
        from core.paths import is_network_path
        resource = self.contract.resource
        if (agent, self.contract.intent) == ("FILE", "read_file") and not is_network_path(resource):
            action, params = "read_file", {"path": resource}
        elif (agent, self.contract.intent) == ("WEB", "read_web") and _requested_url(self.contract.original) == resource:
            action, params = "browser_read", {}
        else:
            return None
        if authorize(agent, self.contract.original, action, params):
            return None
        self.recovery_count += 1
        return {"steps": [{"action": action, "params": params,
                           "description": "Ler o recurso indicado no pedido"}],
                "recovery_strategy": "requested_" + action}

    def artifact_source_error(self, agent, steps):
        """Artefatos derivados de caminhos explícitos exigem leitura real antes da composição."""
        if self.contract.intent != 'deliver_artifact' or agent not in ('CODE', 'DATA'):
            return ''
        if any(step.get('action') == 'create_source_report' for step in steps):
            return ''
        for source in self.contract.sources:
            proven = any(row.get('action') == 'read_file' and row.get('verified') is True
                         and (row.get('independent_check') or {}).get('complete') is True
                         and (row.get('independent_check') or {}).get('identity') == file_identity(source)
                         for row in self.evidence)
            if not proven:
                return 'A origem indicada ainda não foi integralmente lida e conferida. O artefato não será composto com dados presumidos.'
        return ''

    def replan_pending(self, node, failed_plan, planner):
        """Solicita outro plano antes do despacho, sob o objetivo e os limites originais."""
        from core.task_schedule import Availability
        if (self.dry_run or self.interrupted() or self.runtime.stop_reason()
                or self.recovery_count >= 2 or (self.budget and self.budget.stop)
                or self.schedule is None or self.schedule.availability(node) is not Availability.READY
                or failed_plan.get("steps") or failed_plan.get("planning_failure") != "decode"):
            return None
        self.recovery_count += 1
        proposal = planner()
        if self.interrupted() or (self.budget and self.budget.stop):
            return None
        return proposal if isinstance(proposal, dict) else None

    def execute_step(self, agent, action, params, dispatch, *, authorize_patch, allow_directory,
                     adaptive=True, phase_iv=False, retry=False, before_retry=lambda: None,
                     on_patch=lambda _patch: None, review=lambda _params, result: result) -> dict:
        """Admite, observa e adapta um passo com a mesma política em qualquer ponto de entrada."""
        from core.file_recovery import alternative_copy, alternative_read
        from core.cognitive_runtime import recovery
        adaptive, retry = recovery(agent, action, adaptive=adaptive, retry=retry)

        def budget_stop():
            if self.budget is not None and self.budget.stop:
                return {"success": False, "verified": False, "status": "budget_limit",
                        "result": "Orçamento da tarefa esgotado."}
            return None

        def guarded_dispatch(arguments):
            if self.interrupted():
                return {"success": False, "verified": False, "status": "cancelled",
                        "effect_started": False, "result": "Execução interrompida antes do despacho."}
            stopped = budget_stop()
            if stopped:
                return stopped
            if arguments.get('postcondition') is not None:
                from core.effect_contracts import validate_contract
                try:
                    validate_contract(action, arguments)
                except (ValueError, TypeError):
                    return {'success': False, 'verified': False, 'status': 'rejected',
                            'effect_started': False, 'result': 'Pós-condição inválida.'}
                if self.effect_observer is None:
                    return {'success': False, 'verified': False, 'status': 'failed',
                            'effect_started': False, 'result': 'Observador do host indisponível.'}
            effective = deepcopy(arguments)
            if action == 'create_source_report':
                effective['_source_request'] = self._original_goal
            if action == 'delete_file':
                from core.automation_files import expand
                effective['_pre_effect_identity'] = file_identity(expand(arguments.get('path', '')))
            if action == 'revert_project':
                from core.verification import revert_contract
                try:
                    effective['_revert_contract'] = revert_contract(arguments.get('folder', ''))
                except (OSError, ValueError, TypeError):
                    effective['_revert_contract'] = None
            observation = None
            if self.effect_observer is not None:
                observation = self.effect_observer.capture(action, arguments)
                if arguments.get('postcondition') is not None and observation is None:
                    return {'success': False, 'verified': False, 'status': 'failed',
                            'effect_started': False, 'result': 'Alvo da pós-condição indisponível ou ambíguo.'}
                if self.ledger is not None and self.ledger.enabled and self.observation_cursor is not None:
                    target = self.effect_observer.persistent_target(action, arguments, observation)
                    if target is not None:
                        from core.learned_plans import planner_version
                        step, node, session = self.observation_cursor
                        self.ledger._write(self.task_id, {'type': 'note', 'kind': 'effect_observation_target',
                            'step': step, 'node': node, 'session': session, 'policy': planner_version(),
                            'target': target}, required=True)
            dispatched = dict(dispatch(arguments))
            dispatched.pop("independent_check", None)
            from core.phase_timing import timed
            result = timed("verification")(apply_independent_check)(action, effective, dispatched)
            if (action == 'revert_project' and effective.get('_revert_contract')
                    and dispatched.get('success') is True and not dispatched.get('verified')):
                # O handler legado só declara conclusão operacional. A versão capturada pelo host
                # permite conferir o resultado sem depender dessa declaração para iniciar a prova.
                result = timed('verification')(apply_independent_check)(
                    action, effective, {**dispatched, 'verified': True})
            if self.effect_observer is not None and dispatched.get('success') is True and not self.dry_run:
                check = self.effect_observer.check(action, arguments, observation)
                if check is not None:
                    result = {**result, 'independent_check': check, 'verified': check['ok']}
                    if not check['ok']:
                        result.update(success=False, status='uncertain', effect_started=True)
            # Uma revisão pode rebaixar o resultado. Somente o verificador pode elevá-lo.
            independent = deepcopy(result.get("independent_check"))
            evidence_data = deepcopy((result.get("result"), result.get("artifacts")))
            reviewed = result if result.get("false_success") else review(effective, result)
            # A avaliação do agente pode recusar a prova, mas não substituir seus dados.
            if independent and (reviewed.get("result"), reviewed.get("artifacts")) != evidence_data:
                independent = None
            level = min(evidence_level(result, independent), evidence_level(reviewed, independent))
            complete = independent.get("complete") if independent else None
            final = {**reviewed, "evidence_level": int(level), "complete": complete,
                     "executor_confirmed": level >= EvidenceLevel.OBSERVED,
                     "verified": level >= EvidenceLevel.INDEPENDENT and complete is not False,
                     "goal_verified": False, "run_id": self.task_id}
            if complete is False and independent["ok"]:
                final.update(status="partial", success=False, effect_started=True)
            if independent is None:
                final.pop("independent_check", None)
            else:
                final["independent_check"] = independent
            return final

        original = dict(params)
        if action == "browser_read" and agent == "WEB":
            original.pop("_read_view", None)
            original.pop("_expected_url", None)
            original.pop("_read_window", None)
            original.pop("_expected_text", None)
            expected = _requested_url(self._original_goal)
            if expected and not phase_iv:
                original["_expected_url"] = expected
                if re.search(r"\b(confira|verifique|encontre|contenha|contém|trecho literal)\b",
                             self._original_goal, re.I):
                    anchors = re.findall(r'["“]([^"”\r\n]{1,120})["”]', self._original_goal)
                    if len(anchors) == 1 and not anchors[0].startswith(("http://", "https://")):
                        original["_expected_text"] = anchors[0]
        else:
            expected = ""
        file_strategy = {"copy_file": ("source", alternative_copy, "unique_file_in_source_tree"),
                         "read_file": ("path", alternative_read, "unique_read_in_source_tree")}.get(action)

        def replan(result):
            from core.panorama import activity
            activity("recovery", agent=agent, status="started", action=action)
            reason = result.get("failure_reason", "")
            identity = None
            selected = None
            if agent == "FILE" and file_strategy:
                key, choose, name = file_strategy
                proposal = choose(self._original_goal, original, result, self.interrupted, allow_directory)
                if proposal is None:
                    return None
                selected = proposal[key]
                identity = file_identity(selected)
                if identity is None or not stat.S_ISREG(identity[3]):
                    return None
                # Metadados sozinhos não bastam: troca com o mesmo tamanho no mesmo tique de relógio passava
                # despercebida. O conteúdo (SHA-256, arquivos regulares até 16 MiB) entra na identidade.
                from core.verification import bounded_content
                identity = (identity, bounded_content(selected))
                if identity[1] is None:
                    return None
                patch = PlanPatch(name, reason, ((key, selected),))
            elif (expected and reason in ("web_empty", "web_marker_missing") and result.get("observed_url") == expected
                  and type(result.get("observed_window")) is int and result["observed_window"] > 0):
                window = ("_read_window", result["observed_window"])
                if reason == "web_empty":
                    patch = PlanPatch("visible_page_text", reason, (("_read_view", "visible"), window))
                elif self.read_replanner is not None and self.budget is not None and not self.runtime.stop_reason():
                    # Só a decisão folheia o modelo. A evidência, o alvo e os parâmetros ficam locais.
                    try:
                        with budget_scope(self.budget):
                            answer = self.read_replanner(reason, ("visible", "expanded"))
                    except (RequestLimit, ValueError, RuntimeError):
                        return None
                    if not isinstance(answer, dict) or set(answer) != {"strategy"}:
                        return None
                    if answer["strategy"] == "visible":
                        patch = PlanPatch("model_visible_page_text", reason, (("_read_view", "visible"), window))
                    elif answer["strategy"] == "expanded":
                        patch = PlanPatch("model_expanded_page_text", reason, (("max_chars", 12000), window))
                    else:
                        return None
                elif (self.read_replanner is None and original.get("_expected_text")
                      and type(original.get("max_chars", 1500)) is int
                      and 0 < original.get("max_chars", 1500) < 12000):
                    patch = PlanPatch("expanded_same_document", reason, (("max_chars", 12000), window))
                else:
                    return None
            else:
                return None
            updated = original | dict(patch.changes)
            if not authorize_patch(updated):
                return None

            def apply():
                on_patch(patch)
                if not authorize_patch(updated):
                    return {"success": False, "status": "rejected", "result": "Alternativa recusada pela política atual."}
                from core.verification import bounded_content
                if selected and (file_identity(selected), bounded_content(selected)) != identity:
                    return {"success": False, "status": "rejected", "result": "Origem mudou durante o replanejamento."}
                if self.interrupted():
                    return {"success": False, "status": "cancelled", "result": "Replanejamento interrompido."}
                return guarded_dispatch(updated)
            return apply

        eligible = (not self.dry_run and (adaptive or (phase_iv and action == "copy_file"))
                    and ((agent == "FILE" and file_strategy is not None) or bool(expected)))
        def reserve():
            if self.journal is None:
                return
            import sqlite3
            from core.budget_journal import BudgetDenied, Quota
            try:
                self.journal.reserve(agent, Quota(1, 0, 0, 0))
            except sqlite3.Error as error:
                raise BudgetDenied("Registro de orçamento indisponível.") from error

        result = self.runtime.run(lambda: guarded_dispatch(original), reserve=reserve, retry=retry and not self.dry_run,
                                  before_retry=before_retry, replan=replan if eligible else None)
        if classify(result) == "pre_effect_failure":
            result = budget_stop() or result
        row = {**result, "action": action, "outcome": classify(result),
               "evidence_level": result.get("evidence_level", int(EvidenceLevel.DECLARED))}
        if action == 'read_file' and not self.dry_run and row.get('success'):
            from core.file_egress import track
            track(params['path'], identity=(row.get('independent_check') or {}).get('identity'),
                  expected_text=row.get('result') if row.get('complete') is True else None)
        from core.goal import receipt
        self._receipts.append(receipt(row))
        return row
