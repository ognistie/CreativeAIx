"""Consumidores das estratégias RSI aprovadas; segurança e contratos continuam fixos."""


def component(agent, category):
    from core.rsi_components import operational_component
    return operational_component(agent, category)


def route_plan(task):
    mutation = component('MAESTRO', 'routing')
    if not mutation:
        return None
    from core.goal import Goal
    from core.document_artifact import formats_of
    goal = Goal.parse(task)
    intent = {'read_file': 'read_file', 'native_file': 'file_transfer',
              'deliver_artifact': 'artifact', 'read_web': 'web_read'}.get(goal.intent)
    if intent != mutation['intent']:
        return None
    chosen = mutation['preferred_agent']
    if intent == 'artifact':
        formats = formats_of(goal.expected)
        compatible = 'DATA' if formats == ['xlsx'] or formats == ('xlsx',) else 'CODE'
        if chosen != compatible or not formats or goal.sources:
            return None
    from core.plan_validator import validate_plan
    plan = {'analysis': 'Preferência de roteamento RSI compatível com contrato atual.',
            'fast_path': 'rsi_route', 'subtasks': [{'agent': chosen, 'task': task, 'original_task': task}]}
    return plan if validate_plan(task, plan).approved else None


def read_order(subtasks, stages):
    mutation = component('MAESTRO', 'planning')
    if (not mutation or mutation['strategy'] != 'dependencies_first'
            or not all(stage.read_only for stage in stages)
            or any(s.get('removed') for s in subtasks)):
        return None
    from core.task_schedule import TaskSchedule
    schedule = TaskSchedule(subtasks, set())
    remaining = {n.id: set(n.predecessors) for n in schedule.nodes}
    fanout = {n.id: sum(n.id in other.predecessors for other in schedule.nodes) for n in schedule.nodes}
    done, order = set(), []
    while remaining:
        ready = [key for key, deps in remaining.items() if deps <= done]
        if not ready:
            return None
        node = min(ready, key=lambda k: (-fanout[k], k))
        order.append(node)
        done.add(node)
        del remaining[node]
    return tuple(order)


def recovery(agent, action, *, adaptive, retry):
    mutation = component(agent, 'recovery') or component(agent, 'runtime_strategy')
    if not mutation or mutation['action'] != action:
        return adaptive, retry
    strategy = mutation['strategy']
    if strategy == 'stop_on_uncertain':
        return False, False
    if strategy == 'reobserve_before_retry':
        # Cada despacho já faz nova observação no gateway. Não troca a fonte por alternativa.
        return False, retry
    return adaptive, False  # alternate_read: só alternativa validada, sem repetir o mesmo passo.
