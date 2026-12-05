"""Pós-condições declarativas: o plano escolhe o critério; somente o host observa."""
from copy import deepcopy
import hashlib
from pathlib import Path
import re


# Critérios locais por ferramenta. Nenhum deles comprova entrega remota ou autoria.
ACTION_CONTRACTS = {
    'app_search': {'uia', 'dom'}, 'app_task': {'uia', 'files', 'dom'},
    'app_type': {'uia'}, 'blank_document': {'uia'},
    'click': {'uia'}, 'hotkey': {'uia'}, 'open_app': {'window'},
    'open_in_editor': set(), 'open_path': set(),
    'type_text': {'uia'}, 'uia_click': {'uia'}, 'vision_click': {'uia'},
    'vision_type': {'uia'}, 'ext_code_task': {'files'},
    'browser_click': {'uia', 'dom', 'url'}, 'browser_task': {'uia', 'dom', 'url'},
    'open_url': {'uia', 'url'}, 'web_click': {'dom', 'url'}, 'web_key': {'dom', 'url'},
}


def validate_contract(action, params):
    spec = params.get('postcondition')
    if spec is None:
        return
    if not isinstance(spec, dict) or spec.get('kind') not in ACTION_CONTRACTS.get(action, ()):
        raise ValueError('Pós-condição incompatível com a ferramenta.')
    kind = spec['kind']
    if kind == 'window' and action in ('open_path', 'open_in_editor'):
        raise ValueError('Uma janela do aplicativo não comprova a abertura do arquivo solicitado.')
    fields = {'dom': {'kind', 'selector', 'property', 'expected'},
              'uia': {'kind', 'app_name', 'control', 'property', 'expected'},
              'url': {'kind', 'expected'}, 'window': {'kind', 'app_name'},
              'files': {'kind', 'files'}}[kind]
    if set(spec) != fields:
        raise ValueError('Campos da pós-condição ausentes ou desconhecidos.')
    if kind in ('dom', 'uia'):
        allowed = ('value', 'checked', 'text') if kind == 'dom' else ('value', 'toggle', 'selected')
        if spec.get('property') not in allowed:
            raise ValueError('Propriedade não observável pela pós-condição.')
        expected = spec.get('expected')
        if spec['property'] in ('checked', 'selected'):
            valid = type(expected) is bool
        elif spec['property'] == 'toggle':
            valid = type(expected) is int and expected in (0, 1, 2)
        else:
            valid = isinstance(expected, str) and len(expected) <= 8192
        if not valid:
            raise ValueError('Valor esperado da pós-condição inválido.')
    for key in ('selector', 'app_name', 'control'):
        if key in spec and (not isinstance(spec[key], str) or not 1 <= len(spec[key]) <= 512):
            raise ValueError('Alvo explícito da pós-condição obrigatório.')
    if kind == 'url':
        # A política de navegação continua no executor; aqui exigimos endereço absoluto sem credenciais.
        from urllib.parse import urlsplit
        value = spec['expected']
        if not isinstance(value, str) or len(value) > 2048:
            raise ValueError('URL esperada inválida.')
        url = urlsplit(value)
        if url.scheme not in ('http', 'https') or not url.hostname or url.username or url.password:
            raise ValueError('URL esperada inválida.')
    if kind == 'files':
        files = spec['files']
        if not isinstance(files, list) or not 1 <= len(files) <= 32:
            raise ValueError('Pós-condição exige de 1 a 32 arquivos.')
        seen = set()
        for row in files:
            if (not isinstance(row, dict) or set(row) != {'path', 'sha256'}
                    or not isinstance(row['path'], str) or not Path(row['path']).is_absolute()
                    or not isinstance(row['sha256'], str) or not re.fullmatch('[a-f0-9]{64}', row['sha256'])
                    or row['path'] in seen):
                raise ValueError('Arquivo ou hash esperado inválido.')
            seen.add(row['path'])


def _uia_value(edit, property):
    if property == 'value':
        return edit.iface_value.CurrentValue
    if property == 'toggle':
        return int(edit.iface_toggle.CurrentToggleState)
    return bool(edit.iface_selection_item.CurrentIsSelected)


class PostconditionObserver:
    def __init__(self, engine):
        self.engine = engine

    def capture(self, action, params):
        validate_contract(action, params)
        spec = deepcopy(params['postcondition'])
        kind = spec['kind']
        row = {'spec': spec}
        if kind in ('dom', 'url'):
            page = self.engine.browser.page
            if page is None or page.is_closed():
                raise ValueError('Página vinculada indisponível.')
            row.update(page=page, url=page.url)
            if kind == 'url':
                row['before'] = page.url
            else:
                target = page.locator(spec['selector'])
                if target.count() != 1 or target.evaluate("e => e.matches('input[type=password]')"):
                    raise ValueError('Seletor ambíguo ou campo sensível.')
                element = target.element_handle(timeout=1000)
                if element is None:
                    raise ValueError('Elemento indisponível.')
                row['element'] = element
                row['before'] = self._dom_value(element, spec['property'])
        elif kind == 'uia':
            connected = self.engine.il.uia.connect_app(spec['app_name'])
            if not connected.get('success'):
                raise ValueError('Aplicativo indisponível.')
            window = connected['app'].top_window()
            targets = [control for control in window.descendants()[:256]
                       if control.is_visible() and control.window_text() == spec['control']]
            if len(targets) != 1:
                raise ValueError('Controle ausente ou ambíguo.')
            edit = targets[0]
            raw = edit.element_info.element
            if raw.CurrentIsPassword or int(raw.CurrentProcessId) != int(window.process_id()):
                raise ValueError('Controle sensível ou de outro processo.')
            row.update(window=int(window.handle), pid=int(window.process_id()), edit=edit,
                       runtime_id=tuple(raw.GetRuntimeId()), before=_uia_value(edit, spec['property']))
        elif kind == 'files':
            from core.action_policy import authorize
            for entry in spec['files']:
                if authorize('FILE', self.engine.authorized_task, 'read_file', {'path': entry['path']}):
                    raise ValueError('Arquivo da pós-condição fora do pedido.')
            row['before'] = self._files(spec)
        else:
            from core.automation import _app_windows, _KNOWN_EXE, _norm_name
            executable = _KNOWN_EXE.get(_norm_name(spec['app_name']), '')
            if not executable or not executable.endswith('.exe'):
                raise ValueError('Identidade de processo desconhecida.')
            row['before'] = set(_app_windows(spec['app_name']))
        return row

    @staticmethod
    def _dom_value(element, property):
        script = {'value': 'e => e.value', 'checked': 'e => e.checked',
                  'text': 'e => e.textContent'}[property]
        value = element.evaluate(script)
        if not isinstance(value, (str, bool)) or isinstance(value, str) and len(value) > 8192:
            raise ValueError('Valor DOM fora do contrato.')
        return value

    @staticmethod
    def _files(spec):
        from core.resumable_reads import _plain_source
        from core.verification import bounded_content, file_identity
        values = []
        for entry in spec['files']:
            path = entry['path']
            if not _plain_source(Path(path)):
                raise ValueError('Arquivo redirecionado.')
            before = file_identity(path)
            content = bounded_content(path) if before is not None else None
            if before != file_identity(path):
                raise ValueError('Arquivo mudou durante a observação.')
            values.append(content)
        return values

    def check(self, action, params, before):
        ok = False
        try:
            spec = before['spec']
            validate_contract(action, params)
            if spec != params['postcondition']:
                raise ValueError('Contrato alterado durante o despacho.')
            kind = spec['kind']
            if kind in ('dom', 'url'):
                page = self.engine.browser.page
                if page is not before['page'] or page.is_closed():
                    raise ValueError('Página substituída.')
                if kind == 'url':
                    now = page.url
                else:
                    if (page.url != before['url'] or not before['element'].evaluate('e => e.isConnected')
                            or page.locator(spec['selector']).count() != 1
                            or not page.locator(spec['selector']).evaluate('(e, old) => e === old', before['element'])):
                        raise ValueError('Documento ou elemento substituído.')
                    now = self._dom_value(before['element'], spec['property'])
                ok = now == spec['expected'] and type(now) is type(spec['expected']) and now != before['before']
            elif kind == 'uia':
                raw = before['edit'].element_info.element
                # Wrapper, RuntimeId e PID precisam continuar correspondendo ao controle original.
                now = _uia_value(before['edit'], spec['property'])
                ok = (tuple(raw.GetRuntimeId()) == before['runtime_id'] and not raw.CurrentIsPassword
                      and int(before['edit'].top_level_parent().handle) == before['window']
                      and int(raw.CurrentProcessId) == before['pid'] and now != before['before']
                      and now == spec['expected'] and type(now) is type(spec['expected']))
            elif kind == 'files':
                now = self._files(spec)
                ok = now == [entry['sha256'] for entry in spec['files']] and now != before['before']
            else:
                from core.automation import _app_windows, _KNOWN_EXE, _norm_name, _process_matches
                executable = _KNOWN_EXE.get(_norm_name(spec['app_name']), '')
                # Título sozinho não identifica o processo que abriu o recurso.
                new = set(_app_windows(spec['app_name'])) - before['before']
                ok = bool(executable and executable.endswith('.exe') and len(new) == 1
                          and _process_matches(next(iter(new)), executable))
        except Exception:
            pass
        return {'action': action, 'method': 'host_declared_postcondition', 'ok': bool(ok),
                'resource': hashlib.sha256(str(params.get('postcondition', {})).encode()).hexdigest(),
                'version': 'postcondition-v1', 'complete': True,
                'observed': 'Transição local conferida' if ok else 'Transição local não comprovada',
                'scope': 'pós-condição local explícita; não comprova efeito remoto nem objetivo integral'}
