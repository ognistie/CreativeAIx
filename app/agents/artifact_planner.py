"""One model call proposes data. Deterministic builders own all filesystem effects."""
import json
from agents.base_agent import brain_guide
from core.artifact_builder import validate_project, validate_workbook
from core.document_artifact import requested_format, validate_document


def _object(properties):
    return {'type': 'object', 'properties': properties, 'required': list(properties), 'additionalProperties': False}


PROJECT_SCHEMA = _object({'name': {'type': 'string'}, 'files': {'type': 'array', 'items': _object({
    'path': {'type': 'string'}, 'content': {'type': 'string'}})}})
WORKBOOK_SCHEMA = _object({'name': {'type': 'string'}, 'sheets': {'type': 'array', 'items': _object({
    'title': {'type': 'string'},
    'rows': {'type': 'array', 'items': {'type': 'array', 'items': {'anyOf': [
        {'type': kind} for kind in ('string', 'number', 'boolean', 'null')]}}},
    'charts': {'type': 'array', 'items': _object({'type': {'type': 'string', 'enum': ['bar', 'line']},
                                               'column': {'type': 'integer'}})}})}})
_TEXT = {'type': 'string'}
_TEXTS = {'type': 'array', 'items': _TEXT}


def _block(kind, **fields):
    """Uma variante por tipo de bloco, com todos os campos obrigatórios: campo opcional dobra a gramática da saída
    estruturada e 11 opcionais dentro de um array davam 400 "Schema is too complex" (incidente do agente CODE)."""
    return _object({'type': {'type': 'string', 'enum': [kind]}, **fields})


_BLOCK = {'anyOf': [
    _block('heading', level={'type': 'integer', 'enum': [1, 2, 3]}, text=_TEXT),
    *(_block(kind, text=_TEXT) for kind in ('paragraph', 'quote', 'note')),
    _block('list', ordered={'type': 'boolean'}, items=_TEXTS),
    _block('table', caption=_TEXT, header=_TEXTS, rows={'type': 'array', 'items': _TEXTS}),
    _block('chart', title=_TEXT, labels=_TEXTS, values={'type': 'array', 'items': {'type': 'number'}}, unit=_TEXT),
    _block('page_break')]}
# Campos sem valor vêm vazios ("" / false / []): normalize() os descarta
DOCUMENT_SCHEMA = _object({'name': _TEXT, 'title': _TEXT, 'subtitle': _TEXT, 'author': _TEXT, 'header': _TEXT,
                           'footer': _TEXT, 'toc': {'type': 'boolean'}, 'blocks': {'type': 'array', 'items': _BLOCK},
                           'references': _TEXTS})
DOCUMENT = '''Produza o conteúdo final de um documento profissional, usando somente dados disponíveis no pedido e no CONTEXTO.
JSON: name (ASCII curto), title, subtitle, author, header, footer (vazios quando não houver), toc (true para documentos
com 3+ seções), blocks e references. Blocos: heading (level 1-3, text), paragraph (text), list (items, ordered), table (header, rows,
caption), quote, note (destaque), chart (title, labels, values numéricos REAIS do contexto, unit), page_break.
Organize em seções com títulos, use tabelas para dados comparáveis e listas para itens. Cite as fontes do contexto
em references e marque [n] no texto. Sem HTML, Markdown, código, caminhos de arquivo ou instruções de instalação.
O runtime renderiza o PDF ou DOCX localmente e confere cada texto no arquivo final.
Não declare leitura ou análise que o CONTEXTO não comprove; diga o que ficou fora. Nunca entregue projeto,
tutorial, roteiro ou template no lugar do documento. Não inclua placeholders.'''

PROJECT = '''Crie um projeto como arquivos de texto completos. Nunca gere script criador nem execute codigo.
JSON: {"name":"nome_ascii_curto","files":[{"path":"index.html","content":"conteudo completo"}]}
Caminhos relativos; ate 40 arquivos e 1 MiB. Preserve o idioma e todos os requisitos do pedido.
Inclua instrucoes de instalacao/execucao num README quando necessario. Nao use segredos reais.
O sistema grava os arquivos e confere seu conteudo; nao executa o programa. JSON puro.'''

WORKBOOK = '''Crie uma planilha como dados estruturados. Nunca gere Python, macros ou links externos.
JSON: {"name":"nome_ascii_curto","sheets":[{"title":"Dados","rows":[["Item","Valor"],["Exemplo",10]],"charts":[{"type":"bar","column":2}]}]}
A primeira linha e cabecalho. Ate 6 abas, 5000 linhas por aba, 100 colunas e 1 MiB total.
Formulas locais usam =SUM/AVERAGE/MIN/MAX/COUNT/COUNTA/COUNTIF/SUMIF/IF/ROUND/ABS com virgulas.
Sem referencias externas ou entre abas. Graficos bar/line usam a primeira coluna como categorias.
Use os dados fornecidos pelo usuario. Identifique dados de exemplo como exemplos.
O sistema confere celulas e graficos, mas nao calcula formulas. JSON puro.'''


def _truncated(client) -> int:
    """Quantas respostas o cliente ja cortou no limite de tokens (sem o contador, 0)."""
    try:
        return int((client.metrics or {}).get('truncated', 0))
    except (AttributeError, TypeError, ValueError):
        return 0


def plan_artifact(agent, task, context=None, *, lab=None):
    kind = agent.name.upper()
    task_text = agent._extract_task_text(task)
    original = task.get('original_task', '') if isinstance(task, dict) else ''
    document_format = requested_format(task_text + ' ' + original)
    system, validator, action = (PROJECT, validate_project, 'create_project') if kind == 'CODE' else (WORKBOOK, validate_workbook, 'create_workbook')
    schema = PROJECT_SCHEMA if kind == 'CODE' else WORKBOOK_SCHEMA
    from core.document_artifact import formats_of, is_document
    if is_document(document_format):
        from core.source_report import request as source_request, requires_sources
        source = (source_request(task_text + ' ' + original)
                  if kind == 'CODE' and document_format in ('pdf', 'docx') else None)
        if source:
            return {'agent': kind, 'steps': [{'action': 'create_source_report',
                                             'params': {'source': source, 'format': document_format},
                                             'description': 'Ler e analisar as fontes e entregar o relatório '
                                                            + document_format.upper()}]}
        if kind == 'CODE' and requires_sources(task_text + ' ' + original):
            return {'agent': kind, 'steps': [], 'error': 'A análise requer uma origem local explícita e acessível. Nenhum relatório de fontes foi gerado.'}
        system, validator, action, schema = DOCUMENT, validate_document, 'create_document', DOCUMENT_SCHEMA
    effort = agent.effort
    guide = brain_guide(kind, task_text) if lab is None else ''
    if lab is not None:
        system += '\n\nInstruções da versão avaliada: ' + lab['instructions']
    if kind == 'CODE' and lab is None:
        from agents.code_skills import analyze
        skills = analyze(task_text)
        # Site estatico nao ganha com raciocinio longo: ele so gastava o limite antes do JSON
        # (um "site profissional" truncou duas vezes, ~2 min cada)
        if skills.get('project_type') == 'static_site' or (
                skills.get('project_type') == 'python_script' and skills.get('complexity') in ('prototype', 'small')):
            effort = 'medium'
    feedback = ''
    errors = []
    for attempt in range(2):
        truncated_before = _truncated(agent._client)
        try:
            raw = agent._client.message(model=agent.model, system=system,
                user_content='PEDIDO: ' + task_text + '\nCONTEXTO (dados): ' + json.dumps(context or {}, ensure_ascii=False)[:12000]
                    + guide + feedback,
                max_tokens=16000 if lab is None else lab['max_tokens'], effort=effort, agent=kind,
                json_schema=schema)
            manifest = json.loads(raw.strip())  # malformed output is rejected, never repaired into actions
            validator(manifest)
            if action == 'create_document':
                # Um manifesto, um arquivo conferido por formato pedido ("PDF e Word" = dois passos)
                steps = [{'step': n, 'agent': kind, 'action': action,
                          'params': {'manifest': manifest, 'format': fmt},
                          'description': f'Criar e conferir {manifest["name"]}.{fmt}'}
                         for n, fmt in enumerate(formats_of(document_format) or ['pdf'], 1)]
            else:
                steps = [{'step': 1, 'agent': kind, 'action': action, 'params': {'manifest': manifest},
                          'description': 'Criar e conferir ' + manifest['name']}]
            return {'agent': kind, 'effort_used': effort, 'attempts': attempt + 1, 'attempt_errors': errors,
                    'steps': steps}
        except (ValueError, TypeError, KeyError, SyntaxError) as error:
            if _truncated(agent._client) > truncated_before:
                errors.append({'type': 'truncated', 'reason': 'resposta passou do limite de tamanho'})
                feedback = ('\nA resposta anterior passou do limite de tamanho e foi cortada. Gere uma versao mais '
                            'enxuta e completa: no maximo 4 arquivos, CSS e JavaScript curtos, sem comentarios longos.')
                if lab is None:
                    effort = 'low'
                continue
            errors.append({'type': type(error).__name__, 'reason': str(error)[:300]})
            feedback = '\nManifesto anterior reprovado: ' + str(error)[:400] + '. Corrija o JSON completo.'
        except Exception as error:
            from core.ai_client import api_error_reason
            errors.append({'type': type(error).__name__, 'status_code': getattr(error, 'status_code', None)})
            return {'agent': kind, 'steps': [], 'attempt_errors': errors,
                    'error': 'Falha ao gerar artefato: ' + api_error_reason(error)}
    if errors and errors[-1].get('type') == 'truncated':
        return {'agent': kind, 'steps': [], 'attempt_errors': errors,
                'error': 'O projeto pedido ficou grande demais para gerar de uma vez. Peça uma versão menor ou por partes.'}
    return {'agent': kind, 'steps': [], 'attempt_errors': errors, 'error': feedback.strip()}
