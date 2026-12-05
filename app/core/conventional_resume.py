"""Retomada de pedido convencional interrompido (C2), sem repetição cega.

O ledger (core/task_ledger.py) já marca como interrompida a tarefa cujo processo morreu. Este módulo decide, só a
partir dos eventos gravados, o que uma retomada pode fazer:
  - nó concluído com efeito (escrever, clicar, criar) fica como feito e NUNCA roda de novo;
  - nó só de leitura (ler arquivo, ler página, esperar) roda de novo: repetir não muda nada e refaz o contexto;
  - passo com efeito sem resultado conhecido (começou e o app caiu) bloqueia a retomada: só a pessoa confere;
  - nó que parou no meio preserva o prefixo FILE somente com contrato e recibos revalidados pelo host;
    sem esses recibos, bloqueia (retomar repetiria parte dele);
  - o plano retomado é exatamente o gravado (digest), validado de novo pelas políticas no caminho normal.
Concorrência: lease exclusiva do sistema operacional por tarefa (a mesma de core/read_checkpoint) + token de
fencing (época crescente gravada no ledger). Antes de cada nó a época é conferida: quem perdeu a lease para.
"""
from __future__ import annotations

from contextlib import contextmanager
from copy import deepcopy
from dataclasses import dataclass, field
import json
import os
import re

from core.graph_patch import graph_digest
from core.task_ledger import LedgerUnavailable, replay

READ_ONLY = frozenset({
    "wait", "wait_for_window", "wait_for_element", "screenshot", "vision_analyze", "vision_verify",
    "list_files", "find_files", "read_file", "browser_read", "web_read", "focus_window",
})
_GRAPH_KEYS = ("agent", "task", "params", "depends_on", "requires", "original_task", "removed", "patched")
_COMMAND = re.compile(r"/retomar-tarefa (\d{8}_\d{6}_[0-9a-f]{4})")
MAX_GRAPH_BYTES = 64 * 1024
DONE_STATES = {"succeeded", "resumed"}


def parse(text: str) -> str | None:
    match = _COMMAND.fullmatch((text or "").strip())
    return match.group(1) if match else None


def command(task_id: str) -> str:
    return f"/retomar-tarefa {task_id}"


def record_graph(ledger, task_id: str, subtasks: list) -> None:
    """Grava o plano executável (e cada versão depois de um GraphPatch) para uma retomada futura."""
    clean = [{k: deepcopy(sub[k]) for k in _GRAPH_KEYS if k in sub} for sub in subtasks]
    if len(json.dumps(clean, ensure_ascii=False, default=str).encode()) > MAX_GRAPH_BYTES:
        ledger.note(task_id, "graph_plan", digest=graph_digest(clean), truncated=True)
        return
    ledger.note(task_id, "graph_plan", subtasks=clean, digest=graph_digest(clean))


@dataclass(frozen=True)
class ResumePlan:
    task_id: str
    goal: str
    subtasks: tuple = ()
    done: frozenset = frozenset()          # efeitos comprovados: marcados como feitos, não rodam
    rerun: frozenset = frozenset()         # leituras concluídas ou interrompidas: rodam de novo
    pending: frozenset = frozenset()       # nunca começaram
    skipped: frozenset = frozenset()       # pulados pela pessoa na revisão original
    reason: str = ""
    epoch: int = 0
    session_id: str | None = None
    prefixes: dict = field(default_factory=dict)

    @property
    def resumable(self) -> bool:
        return not self.reason

    def summary(self) -> str:
        if self.reason:
            return self.reason
        parts = [f"{len(self.done)} etapa(s) com efeito já feitas (não repetem)"]
        if self.rerun:
            parts.append(f"{len(self.rerun)} leitura(s) refeitas")
        if self.pending:
            parts.append(f"{len(self.pending)} etapa(s) pendentes")
        return "; ".join(parts) + "."


def _epoch(events) -> int:
    return max((e.get("epoch", 0) for e in events if e.get("type") == "note" and e.get("kind") == "lease"
                and type(e.get("epoch")) is int), default=0)


def analyze(ledger, task_id: str, *, session: str | None = None) -> ResumePlan:
    """Só leitura do ledger. Nada é executado aqui. Com `session`, só a conversa dona da tarefa retoma."""
    try:
        events = ledger.events(task_id, strict=True)
    except LedgerUnavailable:
        # Linha final cortada pela queda: o evento não chegou ao disco, então a ação dele não foi despachada
        # (o ledger grava com fsync antes de agir). Qualquer outra linha inválida bloqueia.
        events = ledger.events(task_id)
        try:
            lines = [l for l in ledger._path(task_id).read_text(encoding="utf-8", errors="replace").splitlines()
                     if l.strip()]
        except OSError:
            lines = []
        try:
            json.loads(lines[-1]) if lines else None
            last_cut = False
        except ValueError:
            last_cut = True
        if not lines or not last_cut or len(events) != len(lines) - 1 or not events:
            return ResumePlan(task_id, "", reason="Registro da tarefa corrompido; retomada bloqueada.")
    except (OSError, ValueError):
        return ResumePlan(task_id, "", reason="Registro da tarefa ilegível ou ausente.")
    task = replay(events)
    epoch = _epoch(events)

    def refuse(reason):
        return ResumePlan(task_id, task.get("goal", ""), reason=reason, epoch=epoch,
                          session_id=task.get("session_id"))

    if not task.get("id"):
        return refuse("Tarefa não encontrada no registro.")
    if task["state"] != "interrupted":
        return refuse(f"Só uma tarefa interrompida pode ser retomada (estado: {task['state']}).")
    if task.get("dry_run"):
        return refuse("Simulação não é retomada.")
    if session is not None and task.get("session_id") and task["session_id"] != session:
        return refuse("Esta tarefa pertence a outra conversa; abra a conversa dela para retomar.")
    resumed = [e for e in events if e.get("type") == "note" and e.get("kind") == "resumed_by"]
    if resumed:
        return refuse(f"Esta tarefa já foi retomada em {resumed[-1].get('by', '?')}; retome aquela.")
    graphs = [e for e in events if e.get("type") == "note" and e.get("kind") == "graph_plan"]
    if not graphs or graphs[-1].get("truncated") or not isinstance(graphs[-1].get("subtasks"), list):
        return refuse("O plano desta tarefa não ficou registrado; peça de novo.")
    subtasks = graphs[-1]["subtasks"]
    if graph_digest(subtasks) != graphs[-1].get("digest"):
        return refuse("O plano registrado não confere com a assinatura; nada foi executado.")
    try:
        from core.task_schedule import TaskSchedule
        TaskSchedule(subtasks, set())
    except (ValueError, TypeError, AttributeError):
        return refuse("O plano registrado é inválido.")

    state, actions, finished_effect = {}, {}, {}
    for event in events:
        kind = event.get("type")
        if kind == "checkpoint" and isinstance(event.get("cursor"), dict):
            state[event["cursor"].get("subtask")] = event["cursor"].get("state")
        elif kind == "step_started" and type(event.get("node")) is int:
            actions.setdefault(event["node"], set()).add(event.get("action", ""))
    step_node = {e.get("step"): e.get("node") for e in events if e.get("type") == "step_started"}
    for step in task["steps_done"]:
        node = step.get("node", step_node.get(step.get("step")))
        if step.get("action") not in READ_ONLY:
            finished_effect.setdefault(node, []).append(step.get("action"))
    prefixes = {}
    from core.node_progress import recover_prefix
    for node in range(1, len(subtasks) + 1):
        if state.get(node) not in DONE_STATES:
            try:
                prefix = recover_prefix(events, node, task.get('session_id'))
            except (LedgerUnavailable, ValueError, KeyError, TypeError):
                return refuse('O recibo de um efeito anterior divergiu; reconciliação necessária.')
            if prefix:
                prefixes[node] = prefix
    for step in task["steps_uncertain"]:
        if step.get("action") not in READ_ONLY:
            node = step.get("node", step_node.get(step.get("step")))
            if any(row['step'] == step['step'] for row in prefixes.get(node, {}).get('receipts', [])):
                continue
            return refuse(f"A etapa {node} começou um efeito ({step.get('action')}) sem resultado conhecido. "
                          "Confira no computador antes de pedir de novo; nada foi repetido.")
    for step in task["steps_failed"]:
        if step.get("action") not in READ_ONLY:
            node = step.get("node", step_node.get(step.get("step")))
            return refuse(f"A etapa {node} falhou num efeito ({step.get('action')}) antes da interrupção; "
                          "peça de novo para planejar outra vez.")

    done, rerun, pending, skipped = set(), set(), set(), set()
    for node in range(1, len(subtasks) + 1):
        if subtasks[node - 1].get("removed"):
            continue
        current = state.get(node)
        effectful = any(a not in READ_ONLY for a in actions.get(node, ()))
        if current in DONE_STATES:
            (done if effectful or current == "resumed" else rerun).add(node)
        elif current == "skipped":
            skipped.add(node)
        elif current == "halted":
            return refuse(f"A etapa {node} parou esperando confirmação; peça de novo.")
        elif node in prefixes:
            rerun.add(node)
        elif finished_effect.get(node):
            return refuse(f"A etapa {node} parou no meio depois de um efeito ({finished_effect[node][0]}); "
                          "retomar repetiria parte dela.")
        elif actions.get(node):
            rerun.add(node)
        else:
            pending.add(node)
    if not (rerun or pending):
        return refuse("Não há etapa pendente para retomar.")
    return ResumePlan(task_id, task.get("goal", ""), tuple(deepcopy(subtasks)), frozenset(done), frozenset(rerun),
                      frozenset(pending), frozenset(skipped), "", epoch, task.get("session_id"), prefixes)


def reconcile_observations(ledger, task_id, *, session, operator):
    """Reconciliação supervisionada de nós nativos de um único passo, sem repetir ações.

    Prova estado local, não autoria de envio, salvamento ou outro efeito remoto.
    """
    import hashlib
    from core.effect_observation import EffectObserver
    from core.learned_plans import planner_version
    from core.read_checkpoint import _exclusive
    from core.task_schedule import TaskSchedule
    if not isinstance(operator, str) or not operator.strip():
        raise PermissionError('Reconciliação exige operador identificado.')
    with _exclusive(ledger, task_id):
        events = ledger.events(task_id, strict=True)
        task = replay(events)
        if task.get('state') != 'interrupted' or task.get('session_id') != session:
            raise LedgerUnavailable('Tarefa não interrompida ou sessão diferente.')
        graphs = [e for e in events if e.get('type') == 'note' and e.get('kind') == 'graph_plan']
        if not graphs or graph_digest(graphs[-1].get('subtasks', [])) != graphs[-1].get('digest'):
            raise LedgerUnavailable('Grafo persistido sem prova íntegra.')
        schedule = TaskSchedule(graphs[-1]['subtasks'], set())
        targets = {e.get('step'): e for e in events if e.get('type') == 'note'
                   and e.get('kind') == 'effect_observation_target'}
        contracts = {e.get('node'): e.get('actions') for e in events
                     if e.get('type') == 'note' and e.get('kind') == 'node_action_contract'}
        recovered = []
        eligible = {s['step']: s for s in task['steps_uncertain']}
        done = {s['step']: s for s in task['steps_done'] if s.get('status') == 'reconciled_observation'}
        for target in targets.values():
            step, node = target.get('step'), target.get('node')
            pending = eligible.get(step) or done.get(step)
            action = pending.get('action') if pending else None
            if (pending is None or type(node) is not int or not 1 <= node <= len(schedule.nodes)
                    or pending.get('node') != node or target.get('session') != session
                    or target.get('policy') != planner_version() or contracts.get(node) != [action]
                    or target.get('target', {}).get('action') != action):
                continue
            if not EffectObserver.reconcile_target(target['target']):
                continue
            if step not in done:
                ledger._write(task_id, {'type': 'step_finished', 'step': step, 'action': action,
                    'ok': True, 'verified': True, 'evidence_level': 3, 'complete': True,
                    'status': 'reconciled_observation', 'outcome': 'verified',
                    'result': 'Pós-condição local observada; efeito não repetido.'}, required=True)
            cursor = schedule.nodes[node - 1]
            ledger._write(task_id, {'type': 'checkpoint', 'cursor': {'subtask': node,
                'dependency': cursor.dependency, 'predecessors': list(cursor.predecessors), 'state': 'succeeded'}}, required=True)
            ledger._write(task_id, {'type': 'note', 'kind': 'observation_reconciled', 'node': node, 'step': step,
                'operator': hashlib.sha256(operator.strip().encode()).hexdigest()[:16],
                'scope': 'local_postcondition', 'goal_verified': False}, required=True)
            recovered.append(node)
        return {'task_id': task_id, 'reconciled_nodes': sorted(set(recovered)),
                'effects_replayed': 0, 'goal_verified': False}


class Fence:
    """Token de fencing: a retomada só segue enquanto a época gravada for a dela."""

    def __init__(self, ledger, task_id: str, epoch: int):
        self.ledger, self.task_id, self.epoch = ledger, task_id, epoch

    def check(self) -> None:
        if _epoch(self.ledger.events(self.task_id)) != self.epoch:
            raise LedgerUnavailable("Outra retomada assumiu esta tarefa; esta parou antes do próximo passo.")


@contextmanager
def claim(ledger, plan: ResumePlan, new_task_id: str):
    """Lease exclusiva (SO) + nova época. A análise é refeita sob a lease: se mudou, nada roda."""
    if not plan.resumable or not ledger.enabled:
        raise LedgerUnavailable(plan.reason or "Registro desativado.")
    from core.read_checkpoint import _exclusive
    with _exclusive(ledger, plan.task_id):
        fresh = analyze(ledger, plan.task_id)
        if not fresh.resumable or fresh.epoch != plan.epoch or fresh.subtasks != plan.subtasks \
                or fresh.done != plan.done or fresh.prefixes != plan.prefixes:
            raise LedgerUnavailable("A tarefa mudou desde a análise (outra retomada?). Nada foi executado.")
        epoch = plan.epoch + 1
        ledger.note(plan.task_id, "lease", epoch=epoch, pid=os.getpid(), holder=new_task_id)
        ledger.note(plan.task_id, "resumed_by", by=new_task_id)
        yield Fence(ledger, plan.task_id, epoch)
