"""Declarative FILE plans. No shell, Python or executable-open tool in this domain."""
import contextvars
import os
import re

FIELDS = {'open_path': ('path',), 'list_files': ('path',), 'find_files': ('path', 'pattern'), 'read_file': ('path',),
          'create_folder': ('path',), 'copy_file': ('source', 'destination'),
          'move_file': ('source', 'destination'), 'delete_file': ('path',)}

# Pastas que a conversa ja liberou (o Controller define por execucao, na thread dela). "abra o relatorio para
# mim" nao cita caminho: sem isto o agente de Arquivos recusava ("nao vou inferir um escopo") o arquivo que o
# proprio app tinha acabado de criar ou que estava na pasta que a pessoa citou duas falas antes.
CONVERSATION_ROOTS: contextvars.ContextVar = contextvars.ContextVar("file_conversation_roots", default=())


def conversation_roots(session) -> list:
    """Escopo da conversa = pastas que a PESSOA citou nas falas + pastas que o app criou ou abriu nela
    (projeto, pasta aberta, arquivos criados). Nunca o que um modelo descobriu lendo arquivos."""
    from core.paths import existing_prefix, extract_path, is_network_path
    found = []
    from core.context_engine import session_allowed, session_turns
    if not session_allowed(session):
        return []
    turns = session_turns(session)
    for turn in turns if isinstance(turns, (list, tuple)) else []:
        cited = extract_path(getattr(turn, 'said', '') or '')
        path = existing_prefix(cited) if cited else None
        if path:
            found.append(path if os.path.isdir(path) else os.path.dirname(path))
    code = getattr(session, 'code', None) or {}
    if isinstance(code, dict) and code.get('folder'):
        found.append(code['folder'])
    if isinstance(getattr(session, 'folder', None), str):
        found.append(session.folder)
    files = getattr(session, 'files', None)
    found.extend(os.path.dirname(f) for f in (files if isinstance(files, (list, tuple)) else []) if isinstance(f, str) and f)
    return sorted({os.path.realpath(p) for p in found if p and not is_network_path(p) and os.path.isdir(p)})


def request_roots(task):
    from agents.subagents import PathResolver
    from core.paths import extract_path
    roots = PathResolver().run(task).data['folders']
    transfer = direct_roots(task)
    explicit = extract_path(task)
    if transfer:
        # Copiar/mover explícito: as duas pastas citadas; o item movido não vira raiz (mover a raiz é proibido).
        return sorted({os.path.realpath(p) for p in transfer + list(CONVERSATION_ROOTS.get()) if p})
    if explicit:
        roots.append(explicit)
    # Lote explícito de leitura: cada arquivo citado concede somente seu próprio caminho.
    from core.resumable_reads import parse as parse_reads
    batch = parse_reads(task)
    if batch and batch[2] is None:
        roots.extend(batch[1])
    # Sequência nativa: só os parâmetros de caminhos extraídos do pedido inteiro.
    from core.native_workflows import compile_request
    native = compile_request(task)
    if native:
        roots.extend(native['bindings'])
    roots.extend(CONVERSATION_ROOTS.get())
    return sorted({os.path.realpath(p) for p in roots if p})


def validate(steps, roots, allow_delete=False):
    roots = [os.path.normcase(os.path.realpath(r)) for r in roots]
    if not isinstance(steps, list) or not 1 <= len(steps) <= 40:
        return 'Plano FILE deve conter de 1 a 40 operacoes.'
    if not roots:
        return 'Informe a pasta ou caminho a operar; nao vou inferir um escopo.'
    for step in steps:
        if not isinstance(step, dict):
            return 'Operacao invalida.'
        action, params = step.get('action'), step.get('params')
        if action not in FIELDS or not isinstance(params, dict):
            return 'FILE aceita apenas ferramentas de arquivo declarativas.'
        if action == 'delete_file' and not allow_delete:
            return 'Exclusao requer confirmacao explicita no pedido original.'
        for key in FIELDS[action]:
            value = params.get(key)
            if not isinstance(value, str) or not value.strip():
                return f'Parametro obrigatorio: {key}.'
            if key == 'pattern':
                if '/' in value or '\\' in value or '..' in value:
                    return 'Pattern deve ser apenas um nome, sem caminho.'
                continue
            if not os.path.isabs(os.path.expanduser(os.path.expandvars(value))):
                return 'Caminhos devem ser absolutos.'
            path = os.path.normcase(os.path.realpath(os.path.expanduser(os.path.expandvars(value))))
            inside = False
            for root in roots:
                try:
                    inside = inside or os.path.commonpath([root, path]) == root
                except ValueError:
                    continue
            if not inside:
                return f'Caminho fora do escopo do pedido: {value}'
            if action in ('delete_file', 'move_file') and path in roots:
                return 'Operar a raiz inteira exige um procedimento separado; escolha arquivos internos.'
    return ''


_QUOTED = r'"([^"\r\n]+)"'
_DRIVE = re.compile(r'[A-Za-z]:[\\/]')
_CREATE = re.compile(r'(?:crie|criar|cria)\s+(?:a\s+|uma\s+)?(?:nova\s+)?pasta\s+' + _QUOTED, re.I)
_TRANSFER = re.compile(r'(copie|copiar|copia|mova|mover|move)\s+(?:o\s+arquivo\s+|a\s+pasta\s+)?' + _QUOTED
                       + r'\s+para\s+(a\s+pasta\s+)?' + _QUOTED, re.I)


def direct_steps(task):
    """Pedido de UMA operação com caminhos absolutos entre aspas -> passos declarativos, sem modelo.
    "Crie a pasta "C:\\x"", "Copie "C:\\a.txt" para a pasta "C:\\b"", "Mova "C:\\a" para "C:\\c"". Composto,
    relativo, de rede ou ambíguo devolve None e segue para o planejamento normal."""
    from core.paths import is_network_path
    text = (task or '').strip().rstrip('.!')
    created = _CREATE.fullmatch(text)
    if created:
        paths = [created[1]]
        steps = [{'step': 1, 'action': 'create_folder', 'params': {'path': created[1]},
                  'description': f'Criar a pasta {created[1]}'}]
    else:
        moved = _TRANSFER.fullmatch(text)
        if not moved:
            return None
        verb, source, into, target = moved.groups()
        # Recusar rede e entradas não locais antes de qualquer consulta ao sistema de arquivos.
        if any(not _DRIVE.match(path) or is_network_path(path) or '{' in path for path in (source, target)):
            return None
        # lstat de cada ancestral antes de isdir: uma junção local também pode apontar para rede.
        import stat
        from pathlib import Path
        try:
            candidate = Path(target)
            for node in (*reversed(candidate.parents), candidate):
                try:
                    info = node.lstat()
                except FileNotFoundError:
                    break
                if stat.S_ISLNK(info.st_mode) or getattr(info, 'st_file_attributes', 0) & 0x400:
                    return None
        except OSError:
            return None
        action = 'copy_file' if verb.lower().startswith('cop') else 'move_file'
        # "para a pasta X" ou X que já é pasta: o item entra nela com o mesmo nome; senão X é o novo caminho.
        name = os.path.basename(source.rstrip('\\/'))
        destination = os.path.join(target, name) if (into or os.path.isdir(target)) and name else target
        paths = [source, target]
        steps = [{'step': 1, 'action': action, 'params': {'source': source, 'destination': destination},
                  'description': f'{"Copiar" if action == "copy_file" else "Mover"} {name or source}'}]
    if any(not _DRIVE.match(path) or is_network_path(path) or '{' in path for path in paths):
        return None
    return steps


def direct_roots(task):
    """Escopo de uma transferência explícita: a pasta da origem e a do destino, ambas citadas pela pessoa."""
    steps = direct_steps(task)
    if not steps or steps[0]['action'] not in ('copy_file', 'move_file'):
        return []
    params = steps[0]['params']
    return [os.path.dirname(params['source'].rstrip('\\/')), os.path.dirname(params['destination'])]
