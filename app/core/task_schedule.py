"""Estado de dependências de um plano validado, sem dependência de Qt ou I/O."""
from dataclasses import dataclass
from enum import Enum


class Availability(Enum):
    READY = "ready"
    SKIPPED = "skipped"
    BLOCKED = "blocked"


@dataclass(frozen=True)
class SubtaskNode:
    id: int
    dependency: int | None
    predecessors: tuple[int, ...] = ()


class TaskSchedule:
    """Usa os índices públicos do plano como IDs estáveis dentro da execução."""

    def __init__(self, subtasks: list[dict], skipped: set[int]):
        nodes = []
        # Nó removido por GraphPatch fica no plano (ids estáveis no ledger), mas nunca executa
        skipped = set(skipped) | {i for i, sub in enumerate(subtasks, 1) if sub.get("removed")}
        for i, sub in enumerate(subtasks, 1):
            primary = sub.get("depends_on")
            extra = sub.get("requires", [])
            if not isinstance(extra, list):
                raise ValueError("Lista de dependências inválida.")
            deps = (() if primary is None else (primary,)) + tuple(extra)
            if any(type(d) is not int or not 1 <= d < i for d in deps) or len(set(deps)) != len(deps):
                raise ValueError("Dependência inválida para execução.")
            nodes.append(SubtaskNode(i, primary, deps))
        self.nodes = tuple(nodes)
        self._invalid = set()
        from copy import deepcopy
        self._plan = deepcopy(subtasks)
        self._skipped = set(skipped)
        self._completed: dict[int, bool] = {}

    def matches(self, subtasks):
        return self._plan == subtasks

    @property
    def complete(self):
        return bool(self.nodes) and not self._invalid and all(self._completed.get(n.id) is True for n in self.nodes)

    def rebuilt(self, subtasks: list[dict]) -> "TaskSchedule":
        """Novo agendamento para o plano depois de um GraphPatch, preservando o que já terminou."""
        new = TaskSchedule(subtasks, self._skipped)
        for node_id, ok in self._completed.items():
            if node_id <= len(new.nodes) and not subtasks[node_id - 1].get("removed"):
                new._completed[node_id] = ok
        new._invalid = set(self._invalid)
        return new

    @property
    def finished(self) -> set:
        return set(self._completed)

    def mark_prior(self, node_id: int) -> None:
        """Retomada: efeito já comprovado na tarefa interrompida conta como concluído e nunca é despachado."""
        if not 1 <= node_id <= len(self.nodes) or node_id in self._skipped:
            raise ValueError("Etapa anterior inválida para retomada.")
        self._completed[node_id] = True

    @property
    def succeeded(self) -> set:
        return {node_id for node_id, ok in self._completed.items() if ok}

    def invalidate(self, node):
        # Mantém o registro dos efeitos anteriores. Invalidar nunca libera novo despacho.
        self._invalid.add(node.id)
        for other in self.nodes:
            if self._invalid.intersection(other.predecessors):
                self._invalid.add(other.id)

    def availability(self, node: SubtaskNode) -> Availability:
        if node.id in self._skipped or self._skipped.intersection(node.predecessors):
            self._skipped.add(node.id)
            return Availability.SKIPPED
        if node.id in self._invalid or node.id in self._completed or any(
                self._completed.get(d) is not True for d in node.predecessors):
            return Availability.BLOCKED
        return Availability.READY

    def finish(self, node: SubtaskNode, success: bool) -> None:
        if node not in self.nodes or self.availability(node) != Availability.READY:
            raise ValueError("Etapa indisponível ou já concluída.")
        self._completed[node.id] = success
