"""Compila passos de um nó lógico em fronteiras duráveis de um único efeito."""
from copy import deepcopy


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
            if predecessors:
                child['depends_on'] = predecessors[0]
                if len(predecessors) > 1:
                    child['requires'] = predecessors[1:]
            expanded.append(child)
            predecessors = [len(expanded)]
        tails[logical_id] = len(expanded)
    return expanded
