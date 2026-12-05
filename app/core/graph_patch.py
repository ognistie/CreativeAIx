"""GraphPatch: mudança estrutural tipada, transacional e versionada do grafo de subtarefas (C1).

O modelo pode PROPOR; quem decide é este módulo. Um patch:
  - vale só para a versão do grafo em que foi proposto (`base` = digest do plano atual): patch obsoleto é recusado;
  - adiciona nós ao fim, substitui, remove ou reconecta apenas nós PENDENTES (nunca concluídos, iniciados ou incertos);
  - mantém o grafo acíclico por construção (toda dependência aponta para um nó de id menor);
  - usa só agentes conhecidos e passa pelas mesmas políticas do plano (plan_validator), com o pedido ORIGINAL;
  - não amplia escopo: nada de agente novo fora da lista, efeito não pedido (POL-009) ou plano acima do teto;
  - é aplicado no máximo MAX_PATCHES vezes por execução e registrado com razão e evidência.
Nada no patch é código: são subtarefas declarativas iguais às do Maestro.
"""
from __future__ import annotations

import hashlib
import json
from copy import deepcopy
from dataclasses import dataclass, field

MAX_PATCHES = 2
MAX_NODES = 8
_ALLOWED_KEYS = {"base", "reason", "evidence", "add", "replace", "remove"}
_NODE_KEYS = {"agent", "task", "params", "requires"}


class PatchRejected(ValueError):
    """Motivo legível; o grafo atual continua valendo."""


def graph_digest(subtasks: list[dict]) -> str:
    return hashlib.sha256(json.dumps(subtasks, sort_keys=True, ensure_ascii=True, default=str).encode()).hexdigest()


@dataclass(frozen=True)
class GraphPatch:
    base: str
    reason: str
    evidence: str = ""
    add: tuple = ()
    replace: tuple = ()          # ((id, nó), ...)
    remove: tuple = ()
    ops: dict = field(default_factory=dict)

    @classmethod
    def parse(cls, data) -> "GraphPatch":
        if not isinstance(data, dict) or set(data) - _ALLOWED_KEYS or "base" not in data:
            raise PatchRejected("Patch fora do formato (campos desconhecidos ou sem versão do grafo).")
        if not isinstance(data.get("reason"), str) or not 3 <= len(data["reason"].strip()) <= 400:
            raise PatchRejected("Patch sem razão operacional.")
        add = data.get("add") or []
        replace = data.get("replace") or []
        remove = data.get("remove") or []
        if not all(isinstance(v, list) for v in (add, replace, remove)):
            raise PatchRejected("Operações do patch devem ser listas.")
        rep = []
        for item in replace:
            if not isinstance(item, dict) or set(item) != {"node", "with"} or type(item["node"]) is not int:
                raise PatchRejected("Substituição deve indicar node e with.")
            rep.append((item["node"], item["with"]))
        if any(type(n) is not int for n in remove):
            raise PatchRejected("Remoção deve listar ids de nós.")
        if not (add or rep or remove):
            raise PatchRejected("Patch vazio.")
        return cls(str(data["base"]), data["reason"].strip(), str(data.get("evidence") or "")[:400],
                   tuple(add), tuple(rep), tuple(remove),
                   {"add": len(add), "replace": [n for n, _ in rep], "remove": list(remove)})


def _node(raw, position, total_before, where):
    if not isinstance(raw, dict) or set(raw) - _NODE_KEYS or not {"agent", "task"} <= set(raw):
        raise PatchRejected(f"{where}: nó deve ter agent e task (e opcionalmente params e requires).")
    agent, task = raw["agent"], raw["task"]
    params, requires = raw.get("params", {}), raw.get("requires", [])
    if not isinstance(agent, str) or not isinstance(task, str) or not 1 <= len(task.strip()) <= 4000:
        raise PatchRejected(f"{where}: agente ou tarefa inválidos.")
    if not isinstance(params, dict) or not isinstance(requires, list):
        raise PatchRejected(f"{where}: params ou requires inválidos.")
    if any(type(d) is not int or not 1 <= d < position for d in requires) or len(set(requires)) != len(requires):
        raise PatchRejected(f"{where}: dependência deve apontar para um nó anterior (o grafo continua acíclico).")
    node = {"agent": agent.upper(), "task": task.strip(), "params": deepcopy(params), "patched": True}
    if requires:
        node["depends_on"] = requires[0]
        if len(requires) > 1:
            node["requires"] = list(requires[1:])
    return node


def _deps(node) -> set:
    deps = set(node.get("requires") or [])
    if node.get("depends_on") is not None:
        deps.add(node["depends_on"])
    return deps


def apply_patch(subtasks: list[dict], patch: GraphPatch, *, completed: set, started: set, original: str,
                allowed_agents: set) -> tuple[list[dict], set]:
    """-> (novo plano, ids removidos). Levanta PatchRejected; o plano recebido nunca é alterado."""
    if patch.base != graph_digest(subtasks):
        raise PatchRejected("Patch obsoleto: o grafo mudou depois da proposta.")
    frozen = set(completed) | set(started)
    total = len(subtasks)
    touched = [n for n, _ in patch.replace] + list(patch.remove)
    if len(set(touched)) != len(touched):
        raise PatchRejected("O mesmo nó aparece em mais de uma operação.")
    for n in touched:
        if not 1 <= n <= total:
            raise PatchRejected(f"Nó {n} não existe.")
        if n in frozen:
            raise PatchRejected(f"Nó {n} já concluído ou iniciado: só nós pendentes podem mudar.")
        if subtasks[n - 1].get("removed"):
            raise PatchRejected(f"Nó {n} já foi removido.")
    new = deepcopy(subtasks)
    for n, raw in patch.replace:
        new[n - 1] = _node(raw, n, total, f"substituição do nó {n}")
    removed = set(patch.remove)
    for n in removed:
        new[n - 1] = {**new[n - 1], "removed": True}
    for i, raw in enumerate(patch.add):
        position = total + i + 1
        new.append(_node(raw, position, total, f"nó novo {position}"))
    if len(new) > MAX_NODES:
        raise PatchRejected(f"O grafo passaria de {MAX_NODES} nós.")
    for i, node in enumerate(new, 1):
        if node.get("removed"):
            continue
        dead = _deps(node) & {j for j, other in enumerate(new, 1) if other.get("removed")}
        if dead:
            raise PatchRejected(f"Nó {i} dependeria de nó removido ({sorted(dead)}).")
    changed = [new[n - 1] for n, _ in patch.replace] + new[total:]
    for node in changed:
        if node["agent"] not in allowed_agents:
            raise PatchRejected(f"Agente {node['agent']} não está disponível nesta execução.")
    if changed:
        from core.plan_validator import validate_plan
        check = validate_plan(original, {"subtasks": [{k: v for k, v in node.items()
                                                        if k in ("agent", "task", "params")} for node in changed]})
        if not check.approved:
            raise PatchRejected("Patch recusado pelas políticas: " + check.summary())
    if not any(not node.get("removed") for node in new):
        raise PatchRejected("O patch removeria todo o trabalho.")
    return new, removed
