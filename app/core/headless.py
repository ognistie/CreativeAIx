"""Entrada declarativa sem Qt; reutiliza políticas, orçamento e grafo durável."""
from copy import deepcopy
import json
import stat

from core.action_policy import authorize
from core.composed_runtime import Stage, UnavailableBeforeEffect, execute_graph, open_graph
from core.plan_validator import validate_plan, validate_steps
from core.run_context import RunContext
from core.task_ledger import LedgerUnavailable
from core.verification import bounded_content, file_identity, independent_check


# Não inicia interface, modelos, subprocessos arbitrários nem gateways externos.
HEADLESS_ACTIONS = frozenset({
    'read_file', 'create_folder', 'copy_file', 'move_file',
    'create_project', 'edit_project', 'create_workbook', 'create_document', 'create_source_report',
})


def prepare(request):
    """Valida o pedido inteiro antes de construir qualquer executor."""
    if not isinstance(request, dict) or set(request) - {'goal', 'session', 'plan'}:
        raise ValueError('Envelope inválido: use goal, session e plan.')
    goal, session, plan = request.get('goal'), request.get('session'), request.get('plan')
    if not isinstance(goal, str) or not 1 <= len(goal) <= 2000:
        raise ValueError('Objetivo ausente ou longo demais.')
    if not isinstance(session, str) or not 1 <= len(session) <= 160:
        raise ValueError('Sessão explícita obrigatória.')
    validation = validate_plan(goal, plan)
    if not validation.approved:
        raise ValueError(validation.feedback())
    nodes = deepcopy(plan['subtasks'])
    for node in nodes:
        steps = node.get('steps')
        if not isinstance(steps, list) or not 1 <= len(steps) <= 40:
            raise ValueError('Cada nó deve declarar de 1 a 40 passos.')
        checked = validate_steps(node['agent'], node, steps, goal)
        if not checked.approved:
            raise ValueError(checked.feedback())
        for step in steps:
            if not isinstance(step, dict) or step.get('action') not in HEADLESS_ACTIONS:
                raise ValueError('Ação sem contrato headless offline.')
            params = step.get('params')
            if not isinstance(params, dict) or any(str(key).startswith('_') for key in params):
                raise ValueError('Parâmetros internos não podem vir do plano.')
            denied = authorize(node['agent'], goal, step['action'], params)
            if denied:
                raise ValueError(denied)
    from core.headless_plan import expand_effects
    nodes = expand_effects(nodes)
    return goal, session, nodes


def execute(request, ledger, task_id, *, resume=False, max_actions=100, cancelled=lambda: False,
            deadline=None, executor=None, budget=None, patcher=None):
    goal, session, nodes = prepare(request)
    if type(max_actions) is not int or not 1 <= max_actions <= 1000:
        raise ValueError('Limite de ações inválido.')
    run = RunContext(goal, cancelled, deadline, budget=budget, max_actions=max_actions)
    run.task_id = task_id
    from core.effect_observation import EffectObserver
    run.allowed_agents = tuple(sorted({node['agent'] for node in nodes}))
    if executor is None:
        from core.automation import AutomationEngine
        executor = AutomationEngine(headless=True)
    executor.authorized_task = goal
    executor.effect_scope, executor.effect_session = task_id, session
    executor.confirm_effect = lambda _question: False
    executor.should_stop = run.interrupted
    run.effect_observer = EffectObserver(executor)
    def stage_for(index):
        node = nodes[index]
        agent = node['agent']
        steps = node.get('steps') or (node.get('params') or {}).get('steps')
        if not isinstance(steps, list) or len(steps) != 1:
            raise ValueError('Nova estratégia precisa de um passo declarativo validável.')
        checked = validate_steps(agent, node, steps, goal)
        step = steps[0]
        action, params = step['action'], step['params']
        if (not checked.approved or not isinstance(params, dict) or action not in HEADLESS_ACTIONS
                or any(str(key).startswith('_') for key in params) or authorize(agent, goal, action, params)):
            raise ValueError('Nova estratégia ultrapassa a política ou o contrato headless.')

        def attempt(_inputs, agent=agent, action=action, params=params):
            error = run.artifact_source_error(agent, [{'action': action, 'params': params}])
            if error:
                raise LedgerUnavailable(error)
            executor.current_agent = agent
            result = run.execute_step(agent, action, params,
                lambda effective: executor.execute(action, effective),
                authorize_patch=lambda _patch: False, allow_directory=lambda _path: False, adaptive=False)
            if not result.get('verified') or not result.get('success'):
                if result.get('effect_started') is False and result.get('outcome') == 'pre_effect_failure':
                    raise UnavailableBeforeEffect(result.get('failure_reason') or 'pre_effect_failure')
                raise LedgerUnavailable('Etapa sem resultado independente completo: ' + str(result.get('status', 'unverified')))
            return result

        def receipt(result, action=action, params=params):
            # Não persiste textos de arquivos nem respostas completas.
            value = {'artifacts': result.get('artifacts', {}), 'source_evidence': result.get('source_evidence', {})}
            paths = list(value['artifacts'].get('files') or [])
            if value['artifacts'].get('folder'):
                paths.append(value['artifacts']['folder'])
            paths.extend(params[key] for key in ('path', 'destination') if key in params)
            bindings = []
            from core.automation_files import expand
            for path in sorted({expand(path) for path in paths}):
                identity = file_identity(path)
                if identity is None:
                    raise LedgerUnavailable('Resultado sem identidade persistente.')
                if action == 'read_file' and tuple(result.get('independent_check', {}).get('identity') or ()) != identity:
                    raise LedgerUnavailable('A fonte mudou antes da persistência do recibo.')
                directory = stat.S_ISDIR(identity[3])
                content = None if directory else bounded_content(path)
                if not directory and content is None:
                    raise LedgerUnavailable('Conteúdo sem hash estável.')
                bindings.append({'path': path, 'identity': list(identity[:4] if directory else identity), 'content': content})
            value['bindings'] = bindings
            if len(json.dumps(value, ensure_ascii=True).encode()) > 65536:
                raise LedgerUnavailable('Recibo excedeu o limite persistente.')
            return value

        def reconcile(saved, inputs, action=action, params=params, attempt=attempt):
            for binding in saved.get('bindings', ()):
                identity = file_identity(binding['path'])
                original = binding['identity']
                if (identity is None or list(identity[:len(original)]) != original
                        or (binding['content'] is not None and bounded_content(binding['path']) != binding['content'])):
                    return None
            if action == 'read_file':
                return attempt(inputs)  # leitura pode ser repetida; também consome orçamento
            check = independent_check(action, {**params, '_source_request': goal}, saved)
            if check and check.get('ok') and check.get('complete') is not False:
                return {**saved, 'success': True, 'verified': True, 'independent_check': check}
            return None

        return Stage((attempt,), read_only=action == 'read_file', receipt=receipt, reconcile=reconcile)
    stages = [stage_for(i) for i in range(len(nodes))]
    with open_graph(run, ledger, task_id, nodes, stages,
                    scope=['headless-v1', session], resume=resume, persist_deadline=True,
                    stage_for=stage_for if patcher else None) as checkpoint:
        values = execute_graph(run, nodes, stages, checkpoint=checkpoint,
                               patcher=patcher, stage_for=stage_for if patcher else None)
        from core.cli_context import record_completion
        record_completion(checkpoint, values, session)
    from core.memory_retrieval import prompt_text
    outputs = [{'node': node, 'text': prompt_text(value['result']), 'trust': 'data', 'session': session}
               for node, value in sorted(values.items()) if isinstance(value.get('result'), str)
               and value.get('independent_check', {}).get('method') == 'stable_text_excerpt']
    return {'task_id': task_id, 'session': session, 'status': 'verified',
            'outputs': outputs,
            'effect_nodes': [{'node': index, 'logical_node': node.get('logical_node', index),
                              'logical_step': node.get('logical_step', 1)} for index, node in enumerate(nodes, 1)],
            'nodes': sorted(values), 'actions': run.runtime.actions,
            'artifacts': [value.get('artifacts', {}) for value in values.values()],
            'paid_calls': 0 if budget is None or budget.calls == 0 else None,
            'model_usage': {'admitted_calls': budget.calls if budget else 0,
                            'scope': 'current_process; persistent admission remains task-wide',
                            'tokens': budget.tokens if budget else 0,
                            'cost_usd': None if budget and budget._pending else budget.spent if budget else 0.0},
            'verification_scope': 'pós-condições dos passos declarados', 'goal_verified': False}


def compile_goal(goal, session, *, budget, allow_models=False, conversation='', maestro=None, agents=None):
    """O mesmo Maestro/agentes propõe passos; a admissão continua nas políticas do executor."""
    from core.goal import Goal
    from core.lab_budget import RequestLimit, budget_scope
    from core.memory_types import access_scope
    contract = Goal.parse(goal)
    from core.resumable_reads import parse as parse_reads
    batch = parse_reads(goal)
    if batch and batch[2] is None:
        result = {'goal': goal, 'session': session, 'plan': {'subtasks': [
            {'agent': 'FILE', 'task': f'Leia o arquivo "{path}"',
             'steps': [{'action': 'read_file', 'params': {'path': path}}]} for path in batch[1]]}}
        prepare(result)
        return result
    if contract.intent == 'read_file':
        result = {'goal': goal, 'session': session, 'plan': {'subtasks': [
            {'agent': 'FILE', 'task': goal, 'steps': [{'action': 'read_file', 'params': {'path': contract.resource}}]}]}}
        prepare(result)
        return result

    if not allow_models or budget.usd <= 0 or budget.calls_limit < 1:
        raise RequestLimit('Pedido exige planejamento: autorize modelos e forneça orçamento explícito; nada foi executado.')
    with budget_scope(budget), access_scope(session):
        if maestro is None:
            from agents.maestro import Maestro
            maestro = Maestro()
        proposed = maestro.analyze(goal, conversation=conversation)
        if proposed.get('needs_clarification'):
            raise ValueError(proposed.get('question') or 'Pedido precisa de esclarecimento.')
        if not validate_plan(goal, proposed).approved:
            raise ValueError('Plano do Maestro recusado pelas políticas.')
        if agents is None:
            from agents.file_agent import FileAgent
            from agents.code_agent import CodeAgent
            from agents.data_agent import DataAgent
            agents = {'FILE': FileAgent(), 'CODE': CodeAgent(), 'DATA': DataAgent()}
        nodes = []
        for index, sub in enumerate(proposed['subtasks'], 1):
            if sub['agent'] not in agents:
                raise ValueError('O pedido exige agente fora das capacidades headless offline.')
            # Dependências com placeholders precisam de execução/observação intermediária; nunca inventar suas saídas.
            if '{output_' in json.dumps(sub, ensure_ascii=True):
                raise ValueError('Este plano exige resultado intermediário ainda não materializado.')
            plan = agents[sub['agent']].plan({**sub, 'original_task': goal}, context=conversation)
            steps = plan.get('steps')
            checked = validate_steps(sub['agent'], sub, steps, goal)
            if not checked.approved:
                raise ValueError(checked.feedback())
            node = {'agent': sub['agent'], 'task': sub['task'], 'steps': steps}
            for key in ('depends_on', 'requires'):
                if key in sub:
                    node[key] = deepcopy(sub[key])
            nodes.append(node)
        result = {'goal': goal, 'session': session, 'plan': {'subtasks': nodes}}
        prepare(result)
        return result


def model_patch(goal, state, *, budget, session):
    """Proposta por objetivo, compilada por agentes existentes antes de persistir o patch."""
    from core.ai_client import get_client
    from core.config import get_config
    from core.lab_budget import budget_scope
    from core.memory_types import access_scope
    from core.objective_replanner import propose_graph_patch
    from agents.file_agent import FileAgent
    from agents.code_agent import CodeAgent
    from agents.data_agent import DataAgent
    agents = {'FILE': FileAgent(), 'CODE': CodeAgent(), 'DATA': DataAgent()}
    allowed = {node['agent'] for node in state['plan']}
    with budget_scope(budget), access_scope(session):
        patch = propose_graph_patch(get_client(), get_config().get_model('maestro'), goal, state, allowed)
        if patch is None:
            return None
        for raw in list(patch.get('add') or []) + [row['with'] for row in patch.get('replace') or []]:
            agent = raw.get('agent')
            if agent not in agents or agent not in allowed:
                raise ValueError('Replanejamento propôs domínio fora do escopo inicial.')
            planned = agents[agent].plan({**raw, 'original_task': goal}, context='')
            steps = planned.get('steps')
            checked = validate_steps(agent, raw, steps, goal)
            if not checked.approved or len(steps) != 1:
                raise ValueError('Estratégia alternativa sem passo headless admissível.')
            raw['params'] = {'steps': steps}
        return patch
