"""Compila passos de um nó lógico em fronteiras duráveis de um único efeito."""
from copy import deepcopy
import json
import re

# Só artefatos estruturados de um nó anterior; texto lido nunca vira parâmetro de efeito.
STRUCTURED_OUTPUT = re.compile(r"\{output_(path|folder|files)_(\d+)\}")
ANY_OUTPUT = re.compile(r"\{output_[^{}]*\}")


def output_references(value):
    """Nós lógicos citados por marcadores estruturados; recusa marcador textual ou desconhecido."""
    text = json.dumps(value, ensure_ascii=False, default=str)
    if len(ANY_OUTPUT.findall(text)) != len(STRUCTURED_OUTPUT.findall(text)):
        raise ValueError('Este plano exige resultado intermediário ainda não materializado.')
    return sorted({int(number) for _kind, number in STRUCTURED_OUTPUT.findall(text)})


def expand_effects(nodes):
    """IDs antigos permanecem iguais quando todos os nós já declaram um passo."""
    from core.task_schedule import TaskSchedule
    TaskSchedule(nodes, set())
    if all(len(node['steps']) == 1 for node in nodes):
        return deepcopy(nodes)
    expanded, tails = [], {}
    for logical_id, node in enumerate(nodes, 1):
        dependencies = ([] if node.get('depends_on') is None else [node['depends_on']]) + list(node.get('requires') or [])
        predecessors = [tails[dependency] for dependency in dependencies]
        for ordinal, step in enumerate(node['steps'], 1):
            child = {key: deepcopy(value) for key, value in node.items()
                     if key not in ('steps', 'depends_on', 'requires')}
            child.update(steps=[deepcopy(step)], logical_node=logical_id, logical_step=ordinal)
            sources = predecessors + [tails[ref] for ref in output_references(step)
                                      if tails[ref] not in predecessors]
            if sources:
                child['depends_on'] = sources[0]
                if len(sources) > 1:
                    child['requires'] = sources[1:]
            expanded.append(child)
            predecessors = [len(expanded)]
        tails[logical_id] = len(expanded)
    return expanded
