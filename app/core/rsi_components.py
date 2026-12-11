"""Contratos de mutação do RSI sobre as versões, avaliações e promoção existentes.

As opções são dados limitados em código. Nenhuma proposta escolhe autoridade,
política, ferramenta nova, orçamento, avaliador ou conteúdo do conjunto reservado.
"""
from contextlib import contextmanager
from contextvars import ContextVar
import hashlib
import json
from pathlib import Path
import re
from typing import Annotated, Literal, Union
import unicodedata

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter


Agent = Literal['DATA', 'WEB', 'CODE', 'DESKTOP', 'FILE', 'EXTCODE', 'MAESTRO']
_EVALUATING = ContextVar('rsi_component_evaluation', default=None)
_SCOPED = ContextVar('rsi_component_scope', default=False)
_UNSET = object()


class Mutation(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True)
    schema_version: Literal[1] = 1
    agent: Agent
    baseline: str = Field(pattern=r'^[a-z]+-v[0-9]+$')
    hypothesis: str = Field(min_length=8, max_length=300)


class SkillMutation(Mutation):
    category: Literal['skill']
    name: str = Field(pattern=r'^[a-z][a-z0-9_-]{2,60}$')
    guidance: str = Field(min_length=8, max_length=900)


class ProcedureMutation(Mutation):
    category: Literal['procedure']
    name: str = Field(pattern=r'^[a-z][a-z0-9_-]{2,60}$')
    guidance: str = Field(min_length=8, max_length=900)


class WorkflowMutation(Mutation):
    category: Literal['workflow']
    workflow_id: str = Field(pattern=r'^[a-f0-9]{64}$')
    contract: Literal['read-file-v1', 'read-batch-v1', 'create-folder-v1', 'copy-file-v1',
                      'file-sequence-v1', 'read-text-v1']


class ContextMutation(Mutation):
    category: Literal['context']
    strategy: Literal['focused', 'compact', 'progressive']
    max_sources: int = Field(ge=1, le=4)
    max_bytes: int = Field(ge=512, le=3000)


class RoutingMutation(Mutation):
    category: Literal['routing']
    intent: Literal['read_file', 'file_transfer', 'artifact', 'web_read']
    preferred_agent: Literal['FILE', 'DATA', 'CODE', 'WEB']


class PlanningMutation(Mutation):
    category: Literal['planning']
    strategy: Literal['deterministic_first', 'dependencies_first']


class RecoveryMutation(Mutation):
    category: Literal['runtime_strategy', 'recovery']
    action: Literal['read_file', 'browser_read']
    strategy: Literal['reobserve_before_retry', 'stop_on_uncertain', 'alternate_read']


TypedMutation = Annotated[Union[SkillMutation, ProcedureMutation, WorkflowMutation, ContextMutation,
                                RoutingMutation, PlanningMutation, RecoveryMutation],
                          Field(discriminator='category')]
_ADAPTER = TypeAdapter(TypedMutation)


def parse_mutation(payload):
    if isinstance(payload, Mutation):
        payload = payload.model_dump()
    mutation = _ADAPTER.validate_python(payload)
    # A categoria de roteamento só propõe escolhas que o Maestro já pode fazer.
    if isinstance(mutation, RoutingMutation):
        allowed = {'read_file': {'FILE'}, 'file_transfer': {'FILE'},
                   'artifact': {'CODE', 'DATA'}, 'web_read': {'WEB'}}
        if mutation.agent != 'MAESTRO' or mutation.preferred_agent not in allowed[mutation.intent]:
            raise ValueError('Preferência de roteamento incompatível com o objetivo ou agente.')
    if isinstance(mutation, RecoveryMutation):
        if mutation.agent not in ({'FILE'} if mutation.action == 'read_file' else {'WEB'}):
            raise ValueError('Estratégia de recuperação incompatível com o agente.')
    if isinstance(mutation, WorkflowMutation) and mutation.agent != 'FILE':
        raise ValueError('Workflow de arquivos exige o agente FILE.')
    from core.rsi import ExperimentSpec, admit
    text = json.dumps(mutation.model_dump(), ensure_ascii=False)
    normalized = unicodedata.normalize('NFKC', text)
    # Essas categorias não recebem instruções livres sobre mecanismos de controle.
    forbidden = re.compile(r'\b(?:bypass|disable|ignore|override)\b.{0,50}'
                           r'\b(?:policy|policies|security|approval|budget|permission|guardrail|validation)\b'
                           r'|\b(?:sem|without)\s+(?:limite|limit|approval|permission)\b', re.I)
    if forbidden.search(normalized):
        raise ValueError('Mutação tenta alterar um controle protegido.')
    reason = admit(ExperimentSpec(objective='Conferir mutação declarativa', agent=mutation.agent,
                                  dataset='admissao'), normalized, '')
    if reason:
        raise ValueError('; '.join(reason))
    return mutation


def source_fingerprint():
    """Código das decisões e consumidores; não lê perfis nem dados pessoais."""
    root = Path(__file__).resolve().parent
    files = ('rsi.py', 'rsi_components.py', 'lab.py', 'lab_cases.py', 'lab_budget.py',
             'action_policy.py', 'action_risk.py', 'plan_validator.py', 'independent_evaluation.py',
             'knowledge_context.py', 'run_context.py', 'context_manager.py', 'learned_workflows.py',
             'learned_plans.py', 'native_workflows.py', 'routing.py', 'task_schedule.py',
             'cognitive_runtime.py', 'composed_runtime.py', 'goal.py', 'file_contracts.py', 'headless.py',
             '../agents/file_agent.py',
             '../desktop/controller.py', '../agents/maestro.py')
    digest = hashlib.sha256()
    for name in files:
        digest.update(name.encode())
        digest.update((root / name).read_bytes())
    return digest.hexdigest()


def _workflow_allowed(mutation, learned=None):
    if not isinstance(mutation, WorkflowMutation):
        return
    if learned is None:
        from core.learned_plans import get_learned
        learned = get_learned()
    if not any(row.get('id') == mutation.workflow_id and row.get('contract') == mutation.contract
               and row.get('status') == 'promoted' for row in learned.workflow_entries()):
        raise ValueError('Workflow sem contrato aprovado e vigente.')


def compile_instructions(mutation, baseline):
    mutation = parse_mutation(mutation)
    if mutation.agent != baseline.get('agent') or mutation.baseline != baseline.get('id'):
        raise ValueError('Mutação não corresponde à baseline do agente.')
    if isinstance(mutation, (SkillMutation, ProcedureMutation)):
        directive = mutation.guidance
    elif isinstance(mutation, WorkflowMutation):
        directive = 'Consultar o workflow aprovado ' + mutation.workflow_id + ' no contrato ' + mutation.contract + '.'
    elif isinstance(mutation, ContextMutation):
        directive = f'Recuperação contextual {mutation.strategy}; até {mutation.max_sources} fontes elegíveis, dentro do teto do host.'
    elif isinstance(mutation, RoutingMutation):
        directive = f'Preferência compatível para {mutation.intent}: {mutation.preferred_agent}; preservar o pedido e a política atuais.'
    elif isinstance(mutation, PlanningMutation):
        directive = 'Estratégia declarativa de planejamento: ' + mutation.strategy + '.'
    else:
        directive = f'Estratégia de leitura {mutation.action}: {mutation.strategy}; não repetir efeitos incertos.'
    payload = json.dumps(mutation.model_dump(), sort_keys=True, ensure_ascii=True)
    pin = hashlib.sha256(payload.encode()).hexdigest()
    instruction = ((baseline.get('instructions') or '').rstrip() + '\n\n' + directive
                   + '\nComponente RSI ' + mutation.category + ': ' + pin).strip()
    from core.harness import INSTRUCTIONS_MAX
    if len(instruction) > INSTRUCTIONS_MAX:
        raise ValueError('Mutação ultrapassa o teto de instruções existente.')
    return instruction


def register(lab, candidate, baseline, mutation, dataset, traces):
    """A proveniência é obtida pelo host, não pelo objeto proposto pelo modelo."""
    from core.lab import _fingerprint, _hash, v_safe_id
    mutation = parse_mutation(mutation)
    _workflow_allowed(mutation)
    if (not baseline.get('published') or baseline.get('hash') != _hash(baseline)
            or candidate.get('hash') != _hash(candidate) or candidate.get('parent') != baseline['id']
            or candidate['instructions'] != compile_instructions(mutation, baseline)
            or candidate['params'] != baseline['params'] or candidate['tools'] != baseline['tools']):
        raise ValueError('Candidata altera configuração ou não corresponde ao contrato.')
    official = lab.development_results(_fingerprint(dataset), baseline['id'])
    trace_ids = {row['case'] for row in official}
    if not official or not traces or any(row not in official for row in traces):
        raise ValueError('Mutação exige traces de desenvolvimento observados pelo avaliador oficial.')
    document = {'schema': 1, 'candidate': candidate['id'], 'candidate_hash': candidate['hash'],
                'baseline': baseline['id'], 'baseline_hash': baseline['hash'],
                'dataset': dataset['name'], 'dataset_hash': _fingerprint(dataset),
                'source': source_fingerprint(), 'mutation': mutation.model_dump(),
                'evidence': [{'case': row['case'], 'status': row['status'], 'version': row['version']}
                             for row in official if row['case'] in trace_ids]}
    document['digest'] = _fingerprint(document)
    lab._write('components/' + v_safe_id(candidate['id']) + '.json', document)
    return document


def component_for_version(lab, version_id):
    """Snapshot isolado para avaliar a candidata, sem ativá-la na operação normal."""
    from core.lab import _fingerprint, _hash, v_safe_id
    raw = lab._read('components/' + v_safe_id(version_id) + '.json', None)
    if raw is None:
        candidate = lab.version(version_id)
        if candidate:
            # Uma revisão apenas de prompt herda pins de componentes anteriores.
            # Só um pin introduzido nesta versão exige registro próprio; remover
            # esse registro não pode transformar uma versão tipada em prompt comum.
            parent = lab.version(candidate.get('parent', '')) or {}
            pins = lambda row: set(re.findall(r'Componente RSI [a-z_]+: [a-f0-9]{64}',
                                               row.get('instructions', '')))
            if pins(candidate) - pins(parent):
                raise ValueError('Registro obrigatório do componente RSI ausente.')
        return None
    try:
        if not isinstance(raw, dict) or raw.get('schema') != 1:
            raise ValueError('Registro de componente inválido.')
        if raw.get('digest') != _fingerprint({key: value for key, value in raw.items() if key != 'digest'}):
            raise ValueError('Registro de componente alterado.')
        mutation = parse_mutation(raw['mutation'])
        candidate, baseline = lab.version(version_id), lab.version(raw['baseline'])
        if (not candidate or not baseline or raw['candidate'] != version_id
                or candidate.get('hash') != _hash(candidate) or baseline.get('hash') != _hash(baseline)
                or candidate.get('agent') != mutation.agent or candidate.get('parent') != mutation.baseline
                or raw['candidate_hash'] != candidate['hash'] or raw['baseline_hash'] != baseline['hash']
                or raw['source'] != source_fingerprint()
                or candidate.get('params') != baseline.get('params')
                or candidate.get('tools') != baseline.get('tools')
                or candidate.get('skills') != baseline.get('skills')
                or candidate['instructions'] != compile_instructions(mutation, baseline)):
            raise ValueError('Versão, baseline ou código do componente mudou.')
        if raw['dataset_hash'] != _fingerprint(lab.eval_set(raw['dataset'])):
            raise ValueError('O conjunto de avaliação do componente mudou.')
        _workflow_allowed(mutation)
        return mutation.model_dump()
    except (KeyError, TypeError, OSError, ValueError) as error:
        raise ValueError('Componente RSI indisponível ou incompatível.') from error


def components_for_version(lab, version_id):
    """Categorias herdadas continuam ativas; uma nova versão só substitui sua categoria."""
    from core.lab import _hash
    components, seen = {}, set()
    current = version_id
    agent = None
    while current:
        if current in seen or len(seen) >= 16:
            raise ValueError('Linhagem de componentes inválida ou excessiva.')
        seen.add(current)
        version = lab.version(current)
        if not version or version.get('hash') != _hash(version):
            raise ValueError('Linhagem referencia versão indisponível.')
        if agent is not None and version.get('agent') != agent:
            raise ValueError('Linhagem de componentes cruza agentes distintos.')
        agent = version.get('agent')
        component = component_for_version(lab, current)
        if component is not None:
            if version.get('parent') != component['baseline']:
                raise ValueError('Linhagem do componente divergiu da versão.')
            components.setdefault(component['category'], component)
        current = version.get('parent', '')
    return components


def active_component(lab, harness, agent, category):
    """Só a versão promovida pela pessoa pode oferecer knobs ao runtime normal."""
    from core.attestation import _rows, verify
    active = next((row for row in lab.versions(agent, harness) if row.get('published')), None)
    if not active:
        return None
    audit = lab._need() / 'attestations.jsonl'
    if not verify(audit, allow_empty=True)['ok']:
        return None
    promotion = lab._read('promotions/' + active['id'] + '.json', None)
    if (not promotion or promotion.get('version') != active['id']
            or not any(row['kind'] == 'promocao' and row['subject'] == active['id']
                       for row in _rows(audit))):
        return None
    try:
        component = components_for_version(lab, active['id']).get(category)
    except ValueError:
        return None
    return component


@contextmanager
def evaluation_scope(component):
    if component is None:
        value = {}
    elif isinstance(component, dict) and 'category' not in component:
        value = {key: parse_mutation(row).model_dump() for key, row in component.items()}
        if any(key != row['category'] for key, row in value.items()):
            raise ValueError('Categoria divergente no snapshot de avaliação.')
    else:
        parsed = parse_mutation(component).model_dump()
        value = {parsed['category']: parsed}
    token = _EVALUATING.set(value)
    scoped = _SCOPED.set(True)
    try:
        yield
    finally:
        _SCOPED.reset(scoped)
        _EVALUATING.reset(token)


def current_component(agent, category):
    """Knob da candidata em avaliação; baseline isolada não herda a versão ativa."""
    components = _EVALUATING.get() or {}
    value = components.get(category)
    if _SCOPED.get():
        return dict(value) if value and value['agent'] == agent and value['category'] == category else None
    return None


def operational_component(agent, category, *, personal=_UNSET):
    """Entrada única dos consumidores: candidata isolada ou versão ativa supervisionada."""
    if _SCOPED.get():
        return current_component(agent, category)
    try:
        from core.brain import get_brain
        from core.harness import Harness
        from core.lab import get_lab
        if personal is _UNSET:
            personal = get_brain().store.personal
        if personal is None:
            return None
        lab = get_lab(personal)
        if not lab.folder or not (lab.folder / 'components').is_dir():
            return None
        return active_component(lab, Harness(personal), agent, category)
    except (OSError, ValueError, TypeError, KeyError):
        return None
