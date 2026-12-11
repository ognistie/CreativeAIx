"""Entrada declarativa sem Qt; reutiliza políticas, orçamento e grafo durável."""
from copy import deepcopy
import json
import stat

from core.action_policy import authorize
from core.composed_runtime import Stage, UnavailableBeforeEffect, execute_graph, open_graph
from core.headless_plan import STRUCTURED_OUTPUT, output_references
from core.plan_validator import validate_plan, validate_steps
from core.run_context import RunContext
from core.task_ledger import LedgerUnavailable
from core.verification import bounded_content, file_identity, independent_check


# Não inicia interface, modelos, subprocessos arbitrários nem gateways externos.
HEADLESS_ACTIONS = frozenset({
    'read_file', 'create_folder', 'copy_file', 'move_file',
    'create_project', 'edit_project', 'create_workbook', 'create_document', 'create_source_report',
})


def produced_outputs(action, params, result):
    """Caminho, pasta e arquivo que o passo verificado produziu; ambíguo vira None."""
    artifacts = result.get('artifacts') or {}
    files = [path for path in artifacts.get('files') or [] if isinstance(path, str) and path]
    folder = artifacts.get('folder') if isinstance(artifacts.get('folder'), str) and artifacts.get('folder') else None
    if folder is None and action == 'create_folder':
        folder = params.get('path')
    declared = params.get('destination') or params.get('path')
    path = files[0] if len(files) == 1 else (folder if not files else None)
    if path is None and not files and isinstance(declared, str):
        path = declared
    return {'path': path, 'folder': folder, 'files': files[0] if len(files) == 1 else None}


def _produced(kind, value):
    if not isinstance(value, dict) or value.get('success') is False:
        return None
    produced = value.get('produced')
    return produced.get(kind) if isinstance(produced, dict) else None


def materialize(params, inputs, tails):
    """Troca marcadores pelo artefato real do recibo do nó lógico citado; None se faltar evidência."""
    missing = []

    def value_for(match):
        kind, logical = match.group(1), int(match.group(2))
        tail = tails.get(logical)
        produced = _produced(kind, inputs.get(tail)) if tail in inputs else None
        if produced is None:
            missing.append(match.group(0))
            return match.group(0)
        return produced

    def walk(value):
        if isinstance(value, str):
            return STRUCTURED_OUTPUT.sub(value_for, value)
        if isinstance(value, list):
            return [walk(item) for item in value]
        if isinstance(value, dict):
            return {key: walk(item) for key, item in value.items()}
        return value

    concrete = walk(deepcopy(params))
    return None if missing or '{output_' in json.dumps(concrete, ensure_ascii=True) else concrete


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
        # Passo com marcador só tem caminho concreto na execução; lá é validado e autorizado de novo.
        concrete_steps = [step for step in steps if not (isinstance(step, dict) and output_references(step))]
        checked = validate_steps(node['agent'], node, concrete_steps or steps, goal)
        if concrete_steps and not checked.approved:
            raise ValueError(checked.feedback())
        for step in steps:
            if not isinstance(step, dict) or step.get('action') not in HEADLESS_ACTIONS:
                raise ValueError('Ação sem contrato headless offline.')
            params = step.get('params')
            if not isinstance(params, dict) or any(str(key).startswith('_') for key in params):
                raise ValueError('Parâmetros internos não podem vir do plano.')
            references = output_references(params)
            declared = ({node['depends_on']} if node.get('depends_on') is not None else set()) | set(node.get('requires') or ())
            if not set(references) <= declared:
                raise ValueError('Marcador cita nó que não é dependência declarada.')
            if references:
                continue  # política reavaliada com o valor concreto, antes do efeito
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
    tails = {}
    for position, node in enumerate(nodes, 1):
        tails[node.get('logical_node', position)] = position

    def stage_for(index):
        node = nodes[index]
        agent = node['agent']
        steps = node.get('steps') or (node.get('params') or {}).get('steps')
        if not isinstance(steps, list) or len(steps) != 1:
            raise ValueError('Nova estratégia precisa de um passo declarativo validável.')
        step = steps[0]
        action, params = step['action'], step['params']
        templated = isinstance(params, dict) and bool(output_references(params))
        checked = validate_steps(agent, node, steps, goal)
        if ((not templated and not checked.approved) or not isinstance(params, dict) or action not in HEADLESS_ACTIONS
                or any(str(key).startswith('_') for key in params)
                or (not templated and authorize(agent, goal, action, params))):
            raise ValueError('Nova estratégia ultrapassa a política ou o contrato headless.')

        def concrete(inputs, agent=agent, action=action, params=params, node=node):
            if not templated:
                return params
            value = materialize(params, inputs, tails)
            if value is None:
                raise UnavailableBeforeEffect('output_unavailable')
            again = validate_steps(agent, node, [{'action': action, 'params': value}], goal)
            denied = authorize(agent, goal, action, value)
            if not again.approved or denied:
                raise LedgerUnavailable('Valor materializado recusado pela política: ' + (denied or again.feedback()))
            return value

        used = {}  # parâmetros concretos da última tentativa, para o recibo desta etapa

        def attempt(inputs, agent=agent, action=action):
            params = used['params'] = concrete(inputs)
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
            return {**result, 'produced': produced_outputs(action, params, result)}

        def receipt(result, action=action):
            params = used.get('params', step['params'])
            # Não persiste textos de arquivos nem respostas completas.
            value = {'artifacts': result.get('artifacts', {}), 'source_evidence': result.get('source_evidence', {}),
                     'produced': result.get('produced') or produced_outputs(action, params, result)}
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

        def reconcile(saved, inputs, action=action, attempt=attempt):
            try:
                params = concrete(inputs)
            except (UnavailableBeforeEffect, LedgerUnavailable):
                return None  # sem a saída verificada do nó anterior não há como provar este passo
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

    from core.file_contracts import direct_steps
    direct = direct_steps(goal)
    if not direct:
        from core.native_workflows import compile_request
        native = compile_request(goal)
        direct = native['steps'] if native else None
    if direct:
        result = {'goal': goal, 'session': session, 'plan': {'subtasks': [
            {'agent': 'FILE', 'task': goal, 'steps': [{'action': step['action'], 'params': step['params']}
                                                      for step in direct]}]}}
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
            # Só caminho/pasta/arquivo de nó anterior é materializável sem inventar saída; texto lido recusa aqui.
            output_references(sub)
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
