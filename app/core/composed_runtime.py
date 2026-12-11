"""Coordenação headless de operações compostas declaradas pela aplicação."""
from contextlib import contextmanager
from copy import deepcopy
from dataclasses import dataclass
from enum import Enum
from hashlib import sha256
import json
from typing import Callable

from core.task_ledger import LedgerUnavailable
from core.task_schedule import Availability


class UnavailableBeforeEffect(RuntimeError):
    """Pré-condição comprovadamente indisponível antes de qualquer efeito."""


class StageOutcome(Enum):
    """Resultados do adaptador convencional sem recibo reutilizável."""
    FAILED = "failed"
    HALTED = "halted"


class GraphStopped(LedgerUnavailable):
    def __init__(self, reason):
        self.reason = reason
        super().__init__(f"Grafo interrompido antes da próxima operação ({reason}).")


@dataclass(frozen=True)
class PendingOrder:
    nodes: tuple[int, ...]


@dataclass(frozen=True)
class Stage:
    attempts: tuple[Callable, ...]
    read_only: bool = False
    receipt: Callable | None = None
    reconcile: Callable | None = None
    strategies: tuple[str, ...] = ()
    recover: Callable | None = None


def execute_graph(run, subtasks, stages, *, on_replan=lambda node, ordinal: None, checkpoint=None,
                  skipped=(), on_state=lambda node, state: None, allow_incomplete=False,
                  pending_order: PendingOrder | None = None, patcher=None, stage_for=None,
                  on_patch=lambda patch, removed: None):
    """Executa cada nó uma vez. O chamador fornece estratégias e verificadores confiáveis.

    O grafo e os vínculos ficam fixos. Alternativas exigem que o adaptador
    confiável comprove falha anterior ao efeito e orçamento suficiente.

    GraphPatch (C1): com `patcher` e `stage_for`, uma falha observada de nó pode receber uma mudança estrutural
    dos nós pendentes (core/graph_patch.py). `subtasks` e `stages` são listas atualizadas no lugar; nós concluídos
    e seus resultados ficam intactos. Só no caminho convencional (sem checkpoint durável).
    """
    if patcher is not None and (stage_for is None or not isinstance(subtasks, list)
                                or not isinstance(stages, list)):
        raise ValueError("GraphPatch exige plano e estágios mutáveis e construtor de estágios.")
    if len(subtasks) != len(stages) or any(not stage.attempts or (stage.strategies and (
            len(stage.strategies) != len(stage.attempts) or len(set(stage.strategies)) != len(stage.strategies)))
            for stage in stages):
        raise ValueError("Grafo composto incompleto.")
    if checkpoint:
        if allow_incomplete or skipped:
            raise LedgerUnavailable("Execução durável exige o grafo aprovado completo.")
        checkpoint.claim(run, subtasks, stages)
    schedule = run.make_schedule(subtasks, set(skipped))
    completed = {}
    order = tuple(node.id for node in schedule.nodes if not subtasks[node.id - 1].get('removed'))
    if checkpoint and checkpoint.order:
        order = checkpoint.order
    if pending_order is None and checkpoint is None and not skipped:
        from core.cognitive_runtime import read_order
        proposed = read_order(subtasks, stages)
        if proposed is not None:
            pending_order = PendingOrder(proposed)
    if pending_order is not None:
        if skipped or run.interrupted() or not all(stage.read_only for stage in stages):
            raise LedgerUnavailable("Só grafos de leitura aceitam ajuste de ordem.")
        proposed = _checked_order(schedule, pending_order.nodes)
        if checkpoint:
            count = len(checkpoint.saved)
            if proposed[:count] != order[:count]:
                raise LedgerUnavailable("Patch tentou mover nós já concluídos.")
            if proposed != order:
                checkpoint.record("graph_order", order=list(proposed))
        order = proposed
    order = list(order)
    patches = 0
    position = 0
    while position < len(order):
        node_id = order[position]
        position += 1
        node, stage = schedule.nodes[node_id - 1], stages[node_id - 1]
        if getattr(run, "fence", None) is not None:
            try:
                run.fence()
            except (LedgerUnavailable, OSError) as error:
                raise GraphStopped("lease_lost") from error
        if run.interrupted():
            raise GraphStopped("cancelled" if run.cancelled() else "timeout")
        if node_id in getattr(run, "prior_done", ()):
            completed[node_id] = None                # o valor ficou na tarefa interrompida; dependentes não o recebem
            on_state(node, "resumed")                # feito na tarefa interrompida: não repete
            continue
        availability = schedule.availability(node)
        on_state(node, availability.value)
        if availability is not Availability.READY:
            if allow_incomplete:
                continue
            raise LedgerUnavailable("Dependência indisponível no grafo composto.")
        inputs = {key: completed[key] for key in node.predecessors}
        if checkpoint and node.id in checkpoint.saved:
            if stage.reconcile is None:
                raise LedgerUnavailable("Etapa concluída sem verificador de retomada.")
            value = stage.reconcile(checkpoint.saved[node.id], dict(inputs))
            if value is None:
                raise LedgerUnavailable("Evidência do checkpoint divergiu. Revisão manual necessária.")
            schedule.finish(node, True)
            completed[node.id] = value
            continue
        if run.runtime.stop_reason() or (run.budget and run.budget.stop):
            reason = run.runtime.stop_reason() or "budget_limit"
            if allow_incomplete:
                raise GraphStopped(reason)
            raise LedgerUnavailable("Orçamento insuficiente para a próxima etapa.")
        first = checkpoint.next_attempt.get(node.id, 0) if checkpoint else 0
        index = first
        while index < len(stage.attempts):
            if run.runtime.stop_reason() or (run.budget and run.budget.stop):
                raise LedgerUnavailable("Execução interrompida antes da tentativa.")
            attempt = stage.attempts[index]
            if checkpoint and not stage.read_only:
                checkpoint.record("graph_intent", node=node.id)
            try:
                value = attempt(dict(inputs))
            except UnavailableBeforeEffect as failure:
                if checkpoint:
                    checkpoint.record("graph_pre_effect_failure", node=node.id)
                if (index + 1 >= len(stage.attempts)
                        or run.runtime.replans >= run.runtime.max_replans or run.runtime.stop_reason()
                        or (run.budget and run.budget.stop)):
                    if checkpoint and patcher is not None:
                        changed = checkpoint.patch(subtasks, stages, node.id, patcher, stage_for)
                        if changed:
                            schedule = schedule.rebuilt(subtasks)
                            run.schedule = schedule
                            order = list(checkpoint.order)
                            position = len(completed)
                            break
                    raise
                next_index = index + 1
                if run.graph_replanner and stage.strategies:
                    import re
                    reason = str(failure)
                    code = reason if re.fullmatch("[a-z][a-z0-9_]{0,63}", reason) else "precondition_unavailable"
                    choice = run.graph_replanner(run.contract.original, code, stage.strategies[next_index:])
                    if not isinstance(choice, str) or choice not in stage.strategies[next_index:]:
                        raise LedgerUnavailable("Nenhuma alternativa autorizada foi escolhida.") from failure
                    next_index = stage.strategies.index(choice)
                if run.interrupted() or (run.budget and run.budget.stop):
                    raise LedgerUnavailable("Replanejamento interrompido antes do despacho.")
                if checkpoint:
                    from core.budget_journal import Quota
                    run.journal.reserve(subtasks[node.id - 1]["agent"], Quota(1, 0, 0, 0))
                    checkpoint.record("graph_replan", node=node.id, ordinal=next_index + 1)
                run.runtime.actions += 1
                on_replan(node.id, next_index + 1)
                run.runtime.replans += 1
                index = next_index
                continue
            if isinstance(value, StageOutcome):
                if not allow_incomplete:
                    raise LedgerUnavailable("Etapa sem resultado reconciliável.")
                if value is StageOutcome.HALTED:
                    on_state(node, "halted")
                    return completed
                schedule.finish(node, False)
                on_state(node, "failed")
                if patcher is not None:
                    patched = _apply_graph_patch(run, subtasks, stages, schedule, node, patcher, stage_for,
                                                 patches, completed, on_patch)
                    if patched is not None:
                        schedule, replaced, appended = patched
                        patches += 1
                        # Substituídos que já passaram (bloqueados) voltam ao fim; novos entram depois dos ids menores
                        order.extend([n for n in replaced if n not in order[position:]] + appended)
                break
            if checkpoint:
                checkpoint.record("graph_result", node=node.id, receipt=stage.receipt(value))
            schedule.finish(node, True)
            completed[node.id] = value
            on_state(node, "succeeded")
            break
    return completed


def _apply_graph_patch(run, subtasks, stages, schedule, failed, patcher, stage_for, patches, completed, on_patch):
    """Pede um patch ao proponente e só o aceita se apply_patch aprovar. Recusa = grafo inalterado."""
    from core.graph_patch import MAX_PATCHES, GraphPatch, PatchRejected, apply_patch, graph_digest
    if patches >= MAX_PATCHES or run.interrupted() or run.runtime.stop_reason() or (run.budget and run.budget.stop):
        return None
    proposal = patcher({"failed": failed.id, "base": graph_digest(subtasks), "plan": deepcopy(subtasks),
                        "completed": sorted(n for n, ok in schedule._completed.items() if ok)})
    if proposal is None:
        return None
    try:
        patch = proposal if isinstance(proposal, GraphPatch) else GraphPatch.parse(proposal)
        new, removed = apply_patch(subtasks, patch, completed=set(schedule.finished), started=set(),
                                   original=run.contract.original,
                                   allowed_agents=set(getattr(run, "allowed_agents", ()) or ()))
    except PatchRejected as error:
        on_patch(None, str(error))
        return None
    if run.interrupted():
        return None
    before = len(subtasks)
    subtasks[:] = new
    for index in range(before, len(new)):
        stages.append(stage_for(index))
    schedule = schedule.rebuilt(subtasks)
    run.schedule = schedule
    replaced = [n for n, _ in patch.replace]
    on_patch(patch, sorted(removed))
    return schedule, replaced, list(range(before + 1, len(new) + 1))


def _checked_order(schedule, order):
    ids = tuple(order)
    if (len(ids) != len(schedule.nodes) or any(type(node) is not int for node in ids)
            or set(ids) != {node.id for node in schedule.nodes}):
        raise LedgerUnavailable("Patch de ordenação não preserva os nós aprovados.")
    seen = set()
    for node_id in ids:
        if not set(schedule.nodes[node_id - 1].predecessors) <= seen:
            raise LedgerUnavailable("Patch de ordenação viola dependência.")
        seen.add(node_id)
    return ids


class GraphCheckpoint:
    def __init__(self, ledger, task_id, run, subtasks, stages):
        self.ledger, self.task_id, self.run = ledger, task_id, run
        self.subtasks, self.stages = deepcopy(subtasks), tuple(stages)
        self.saved, self.next_attempt, self.order = {}, {}, ()
        self.active, self.claimed = True, False
        self.patches = 0
        self.patch_builder = None

    def patch(self, subtasks, stages, failed, patcher, stage_for):
        """Só uma falha comprovadamente anterior ao efeito permite mudar o nó durável."""
        from core.graph_patch import MAX_PATCHES, GraphPatch, PatchRejected, graph_digest
        if (self.patch_builder is not stage_for or self.patches >= MAX_PATCHES
                or self.run.interrupted() or self.run.runtime.stop_reason()):
            return False
        from core.budget_journal import Quota
        self.run.journal.reserve(subtasks[failed - 1]['agent'], Quota(1, 0, 0, 0))
        self.run.runtime.actions += 1
        proposal = patcher({'failed': failed, 'base': graph_digest(subtasks), 'plan': deepcopy(subtasks),
                            'completed': sorted(self.saved)})
        if proposal is None or self.run.interrupted():
            return False
        patch = proposal if isinstance(proposal, GraphPatch) else GraphPatch.parse(proposal)
        new = _durable_patch_plan(self.run, subtasks, patch, failed, set(self.saved))
        compiled = _compile_durable_stages(self, subtasks, stages, new, stage_for)
        if self.run.interrupted():
            return False
        # Grava antes de tornar a nova versão executável. Queda posterior reaplica a versão persistida.
        data = {'base': patch.base, 'reason': patch.reason, 'evidence': patch.evidence,
                'add': list(patch.add), 'replace': [{'node': n, 'with': raw} for n, raw in patch.replace],
                'remove': list(patch.remove)}
        self.record('graph_patch', node=failed, patch=data, digest=graph_digest(new))
        _install_durable_patch(self, subtasks, stages, new, stage_for, compiled=compiled)
        return True

    def claim(self, run, subtasks, stages):
        if (not self.active or self.claimed or run is not self.run or run.task_id != self.task_id
                or self.subtasks != subtasks or self.stages != tuple(stages)):
            raise LedgerUnavailable("Checkpoint fora de sua concessão ou já utilizado.")
        self.claimed = True

    def record(self, event, **data):
        self.ledger._write(self.task_id, {"type": event, **data}, required=True)


@contextmanager
def open_graph(run, ledger, task_id, subtasks, stages, *, scope, resume=False, per_agent=None,
               persist_deadline=False, stage_for=None):
    """Vincula o grafo a um objetivo, escopo, política, estratégias e limites."""
    from core.read_checkpoint import _exclusive
    from core.task_ledger import _valid_task_id
    from core.learned_plans import planner_version
    from core.task_schedule import TaskSchedule

    if (not ledger.enabled or not _valid_task_id(task_id) or run.dry_run
            or len(subtasks) != len(stages) or not stages
            or any(not stage.attempts or not stage.receipt or not stage.reconcile for stage in stages)):
        raise LedgerUnavailable("Grafo sem registro ou contrato verificável.")
    schedule = TaskSchedule(subtasks, set())
    contract = [run.contract.original, run.contract.roots, scope, subtasks, planner_version(),
                [[len(stage.attempts), stage.read_only, stage.strategies] for stage in stages]]
    if any(stage.recover is not None for stage in stages):
        contract.append([stage.recover is not None for stage in stages])
    if stage_for is not None:
        contract.append(['durable-patch-v1', sorted(run.allowed_agents)])
    binding = sha256(json.dumps(contract, sort_keys=True, ensure_ascii=True).encode()).hexdigest()
    with _exclusive(ledger, task_id):
        checkpoint = GraphCheckpoint(ledger, task_id, run, subtasks, stages)
        checkpoint.patch_builder = stage_for
        if resume:
            events = ledger.events(task_id, strict=True)
            if not events or events[0].get("type") != "graph_created" or events[0].get("binding") != binding:
                raise LedgerUnavailable("Escopo, plano ou política diferentes do checkpoint.")
            pending = None
            failed_before_effect = None
            replans = 0
            default_order = tuple(node.id for node in schedule.nodes)
            for event in events[1:]:
                if event['type'] == 'headless_completed':
                    if pending is not None or set(checkpoint.saved) != set(checkpoint.order or default_order):
                        raise LedgerUnavailable('Conclusão registrada antes do fim do grafo.')
                    continue
                if event['type'] == 'graph_patch':
                    from core.graph_patch import MAX_PATCHES, GraphPatch, graph_digest
                    if (stage_for is None or pending is not None or failed_before_effect != event.get('node')
                            or checkpoint.patches >= MAX_PATCHES):
                        raise LedgerUnavailable('Patch durável fora da fronteira anterior ao efeito.')
                    patch = GraphPatch.parse(event.get('patch'))
                    new = _durable_patch_plan(run, subtasks, patch, event['node'], set(checkpoint.saved))
                    if graph_digest(new) != event.get('digest'):
                        raise LedgerUnavailable('Versão persistida do grafo divergiu.')
                    _install_durable_patch(checkpoint, subtasks, stages, new, stage_for)
                    schedule = TaskSchedule(subtasks, set())
                    default_order = checkpoint.order
                    failed_before_effect = None
                    continue
                if event["type"] == "graph_order":
                    if pending is not None or not all(stage.read_only for stage in stages) or not isinstance(event.get("order"), list):
                        raise LedgerUnavailable("Patch persistido fora da fronteira de admissão.")
                    proposed = _checked_order(schedule, event["order"])
                    progress = len(checkpoint.saved)
                    existing = checkpoint.order or default_order
                    if proposed[:progress] != existing[:progress]:
                        raise LedgerUnavailable("Patch persistido moveu nós já concluídos.")
                    checkpoint.order = proposed
                    continue
                node = event.get("node")
                order = checkpoint.order or default_order
                progress = len(checkpoint.saved)
                if type(node) is not int or progress >= len(order) or node != order[progress]:
                    raise LedgerUnavailable("Histórico composto fora de ordem.")
                stage = stages[node - 1]
                if event["type"] == "graph_pre_effect_failure" and (stage.read_only or pending == node):
                    pending = None
                    failed_before_effect = node
                elif event["type"] == "graph_replan" and pending is None:
                    ordinal = event.get("ordinal")
                    if type(ordinal) is not int or not 2 <= ordinal <= len(stage.attempts):
                        raise LedgerUnavailable("Alternativa persistida inválida.")
                    if ordinal <= checkpoint.next_attempt.get(node, 0) + 1:
                        raise LedgerUnavailable("Alternativa persistida fora da ordem aprovada.")
                    checkpoint.next_attempt[node] = ordinal - 1
                    replans += 1
                elif event["type"] == "graph_intent" and not stage.read_only and pending is None:
                    pending = node
                    failed_before_effect = None
                elif event["type"] == "graph_result" and (stage.read_only or pending == node) and "receipt" in event:
                    checkpoint.saved[node] = event["receipt"]
                    pending = None
                else:
                    raise LedgerUnavailable("Histórico composto inválido.")
            run.runtime.replans = replans
            ledger._seq[task_id] = max(event["seq"] for event in events)
        elif ledger._path(task_id).exists():
            raise LedgerUnavailable("Identificador de execução já utilizado.")
        else:
            checkpoint.record("graph_created", binding=binding)
        run.task_id = task_id
        run.bind_budget_journal(ledger.root, per_agent, persist_deadline=persist_deadline)
        if run.journal.expires is not None:
            from time import time
            if time() >= run.journal.expires:
                raise GraphStopped("timeout")
        if resume and pending is not None:
            stage = stages[pending - 1]
            if stage.recover is None or run.interrupted() or (run.budget and run.budget.stop):
                raise LedgerUnavailable("Efeito incerto. Repetição automática bloqueada.")
            if run.runtime.stop_reason():
                raise LedgerUnavailable("Orçamento insuficiente para reconciliar o efeito.")
            from core.budget_journal import Quota
            run.journal.reserve(subtasks[pending - 1]["agent"], Quota(1, 0, 0, 0))
            run.runtime.actions += 1
            # Os observadores são registrados pela aplicação e recebem apenas entradas reconciliadas.
            restored = {}
            for node_id in checkpoint.order or tuple(node.id for node in schedule.nodes):
                node = schedule.nodes[node_id - 1]
                inputs = {key: restored[key] for key in node.predecessors}
                if node_id == pending:
                    observed = stage.recover(dict(inputs))
                    if observed is None:
                        raise LedgerUnavailable("Estado externo ainda incerto.")
                    receipt = stage.receipt(observed)
                    value = stage.reconcile(receipt, dict(inputs))
                    if value is None or run.interrupted():
                        raise LedgerUnavailable("Efeito sem prova independente de recuperação.")
                    checkpoint.record("graph_result", node=node_id, receipt=receipt)
                    checkpoint.saved[node_id] = receipt
                    break
                prior = stages[node_id - 1]
                value = prior.reconcile(checkpoint.saved[node_id], dict(inputs))
                if value is None:
                    raise LedgerUnavailable("Entrada da recuperação divergiu do checkpoint.")
                restored[node_id] = value
        try:
            yield checkpoint
        finally:
            checkpoint.active = False


def _durable_patch_plan(run, subtasks, patch, failed, completed):
    from core.graph_patch import PatchRejected, apply_patch
    if failed not in {n for n, _ in patch.replace} and failed not in patch.remove:
        raise PatchRejected('Patch durável não substitui a estratégia que falhou; nenhum progresso.')
    new, _ = apply_patch(subtasks, patch, completed=completed, started=set(), original=run.contract.original,
                         allowed_agents=set(run.allowed_agents))
    def meaningful(node):
        steps = node.get('steps') or (node.get('params') or {}).get('steps')
        if steps:
            return {key: value for key, value in {'agent': node.get('agent'), 'steps': steps,
                'depends_on': node.get('depends_on'), 'requires': node.get('requires') or [],
                'removed': node.get('removed', False)}.items()}
        return {k: v for k, v in node.items() if k not in ('patched',)}
    if [meaningful(n) for n in new] == [meaningful(n) for n in subtasks]:
        raise PatchRejected('Patch durável sem progresso.')
    remaining = [n for n, node in enumerate(new, 1) if not node.get('removed') and n not in completed]
    if not remaining:
        raise PatchRejected('Patch durável eliminou todo o trabalho pendente sem resultado substituto.')
    return new


def _compile_durable_stages(checkpoint, subtasks, stages, new, stage_for):
    previous = deepcopy(subtasks)
    try:
        subtasks[:] = new
        compiled = [stages[i] if i + 1 in checkpoint.saved else stage_for(i) for i in range(len(new))]
    finally:
        subtasks[:] = previous
    if any(not stage.attempts or not stage.receipt or not stage.reconcile for stage in compiled):
        raise LedgerUnavailable('Nova estratégia não tem contrato durável completo.')
    return compiled


def _install_durable_patch(checkpoint, subtasks, stages, new, stage_for, *, compiled=None):
    compiled = compiled if compiled is not None else _compile_durable_stages(checkpoint, subtasks, stages, new, stage_for)
    subtasks[:] = new
    stages[:] = compiled
    checkpoint.subtasks, checkpoint.stages = deepcopy(new), tuple(stages)
    checkpoint.order = tuple(n for n, node in enumerate(new, 1) if not node.get('removed'))
    checkpoint.next_attempt = {n: v for n, v in checkpoint.next_attempt.items() if n in checkpoint.saved}
    checkpoint.patches += 1
