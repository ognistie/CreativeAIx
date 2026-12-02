"""Coordenação headless de operações compostas declaradas pela aplicação."""
from contextlib import contextmanager
from copy import deepcopy
from dataclasses import dataclass
from hashlib import sha256
import json
from typing import Callable

from core.task_ledger import LedgerUnavailable
from core.task_schedule import Availability


class UnavailableBeforeEffect(RuntimeError):
    """Pré-condição comprovadamente indisponível antes de qualquer efeito."""


@dataclass(frozen=True)
class Stage:
    attempts: tuple[Callable, ...]
    read_only: bool = False
    receipt: Callable | None = None
    reconcile: Callable | None = None
    strategies: tuple[str, ...] = ()


def execute_graph(run, subtasks, stages, *, on_replan=lambda node, ordinal: None, checkpoint=None):
    """Executa cada nó uma vez. O chamador fornece estratégias e verificadores confiáveis.

    O grafo e os vínculos ficam fixos. Alternativas só são admitidas em nós
    de leitura, com falha explícita antes do efeito e orçamento suficiente.
    """
    if len(subtasks) != len(stages) or any(not stage.attempts or (stage.strategies and (
            len(stage.strategies) != len(stage.attempts) or len(set(stage.strategies)) != len(stage.strategies)))
            for stage in stages):
        raise ValueError("Grafo composto incompleto.")
    if checkpoint:
        checkpoint.claim(run, subtasks, stages)
    schedule = run.make_schedule(subtasks, set())
    completed = {}
    for node, stage in zip(schedule.nodes, stages):
        if schedule.availability(node) is not Availability.READY or run.interrupted():
            raise LedgerUnavailable("Grafo interrompido. Verifique o checkpoint antes de retomar.")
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
            raise LedgerUnavailable("Orçamento insuficiente para a próxima etapa.")
        if checkpoint and not stage.read_only:
            checkpoint.record("graph_intent", node=node.id)
        first = checkpoint.next_attempt.get(node.id, 0) if checkpoint else 0
        index = first
        while index < len(stage.attempts):
            if run.runtime.stop_reason() or (run.budget and run.budget.stop):
                raise LedgerUnavailable("Execução interrompida antes da tentativa.")
            attempt = stage.attempts[index]
            try:
                value = attempt(dict(inputs))
            except UnavailableBeforeEffect as failure:
                if (not stage.read_only or index + 1 >= len(stage.attempts)
                        or run.runtime.replans >= run.runtime.max_replans or run.runtime.stop_reason()
                        or (run.budget and run.budget.stop)):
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
            if checkpoint:
                checkpoint.record("graph_result", node=node.id, receipt=stage.receipt(value))
            schedule.finish(node, True)
            completed[node.id] = value
            break
    return completed


class GraphCheckpoint:
    def __init__(self, ledger, task_id, run, subtasks, stages):
        self.ledger, self.task_id, self.run = ledger, task_id, run
        self.subtasks, self.stages = deepcopy(subtasks), tuple(stages)
        self.saved, self.next_attempt = {}, {}
        self.active, self.claimed = True, False

    def claim(self, run, subtasks, stages):
        if (not self.active or self.claimed or run is not self.run or run.task_id != self.task_id
                or self.subtasks != subtasks or self.stages != tuple(stages)):
            raise LedgerUnavailable("Checkpoint fora de sua concessão ou já utilizado.")
        self.claimed = True

    def record(self, event, **data):
        self.ledger._write(self.task_id, {"type": event, **data}, required=True)


@contextmanager
def open_graph(run, ledger, task_id, subtasks, stages, *, scope, resume=False):
    """Vincula o grafo a um objetivo, escopo, política, estratégias e limites."""
    from core.read_checkpoint import _exclusive
    from core.task_ledger import _valid_task_id
    from core.learned_plans import planner_version
    from core.task_schedule import TaskSchedule

    if (not ledger.enabled or not _valid_task_id(task_id) or run.dry_run
            or len(subtasks) != len(stages) or not stages
            or any(not stage.attempts or not stage.receipt or not stage.reconcile for stage in stages)):
        raise LedgerUnavailable("Grafo sem registro ou contrato verificável.")
    TaskSchedule(subtasks, set())
    contract = [run.contract.original, run.contract.roots, scope, subtasks, planner_version(),
                [[len(stage.attempts), stage.read_only, stage.strategies] for stage in stages]]
    binding = sha256(json.dumps(contract, sort_keys=True, ensure_ascii=True).encode()).hexdigest()
    with _exclusive(ledger, task_id):
        checkpoint = GraphCheckpoint(ledger, task_id, run, subtasks, stages)
        if resume:
            events = ledger.events(task_id, strict=True)
            if not events or events[0].get("type") != "graph_created" or events[0].get("binding") != binding:
                raise LedgerUnavailable("Escopo, plano ou política diferentes do checkpoint.")
            pending = None
            replans = 0
            for event in events[1:]:
                node = event.get("node")
                expected = len(checkpoint.saved) + 1
                if type(node) is not int or node != expected or node > len(stages):
                    raise LedgerUnavailable("Histórico composto fora de ordem.")
                stage = stages[node - 1]
                if event["type"] == "graph_replan" and stage.read_only and pending is None:
                    ordinal = event.get("ordinal")
                    if type(ordinal) is not int or not 2 <= ordinal <= len(stage.attempts):
                        raise LedgerUnavailable("Alternativa persistida inválida.")
                    if ordinal <= checkpoint.next_attempt.get(node, 0) + 1:
                        raise LedgerUnavailable("Alternativa persistida fora da ordem aprovada.")
                    checkpoint.next_attempt[node] = ordinal - 1
                    replans += 1
                elif event["type"] == "graph_intent" and not stage.read_only and pending is None:
                    pending = node
                elif event["type"] == "graph_result" and (stage.read_only or pending == node) and "receipt" in event:
                    checkpoint.saved[node] = event["receipt"]
                    pending = None
                else:
                    raise LedgerUnavailable("Histórico composto inválido.")
            if pending is not None:
                raise LedgerUnavailable("Efeito incerto. Repetição automática bloqueada.")
            run.runtime.replans = replans
            ledger._seq[task_id] = max(event["seq"] for event in events)
        elif ledger._path(task_id).exists():
            raise LedgerUnavailable("Identificador de execução já utilizado.")
        else:
            checkpoint.record("graph_created", binding=binding)
        run.task_id = task_id
        run.bind_budget_journal(ledger.root, persist_deadline=False)
        try:
            yield checkpoint
        finally:
            checkpoint.active = False
