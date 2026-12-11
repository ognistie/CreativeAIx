"""Cliente MCP stdio local: servidores aprovados pelo host, nunca por texto do modelo.

Executa somente scripts Python fixados por digest com o Python do app. O processo
tem contenção e perfil descartável; isso não é sandbox de código não confiável.
Descrições, schemas e resultados do servidor continuam sendo dados.
"""
from dataclasses import dataclass, field
import hashlib
import json
import math
import os
from pathlib import Path
import queue
import re
import signal
import stat
import subprocess
import sys
import tempfile
import threading
import time

FRAME_LIMIT = 65536
TOOL_LIMIT = 100
NAME = re.compile(r'[A-Za-z0-9_-]{1,100}')
SECRET = re.compile(r'(?:sk-[A-Za-z0-9_-]{16,}|(?:api[_-]?key|token|secret|password)\s*[:=]\s*\S{8,})', re.I)


class McpError(RuntimeError):
    pass


class ApprovalRequired(McpError):
    pass


def _plain(path, *, exists=True):
    if not isinstance(path, (str, Path)):
        raise McpError('Recurso precisa ser um caminho local.')
    path = Path(path)
    if not path.is_absolute() or '..' in path.parts or str(path).startswith(('\\\\', '//')):
        raise McpError('Recurso precisa ser local, absoluto e sem redirecionamento.')
    for node in (*reversed(path.parents), path):
        try:
            info = node.lstat()
        except FileNotFoundError:
            if exists or node != path:
                raise McpError('Recurso indisponível.') from None
            continue
        if stat.S_ISLNK(info.st_mode) or getattr(info, 'st_file_attributes', 0) & 0x400:
            raise McpError('Recurso redirecionado recusado.')
    return path


def _json(value):
    try:
        raw = json.dumps(value, ensure_ascii=True, allow_nan=False).encode('utf-8')
    except (ValueError, TypeError, RecursionError):
        raise McpError('Dados MCP inválidos.') from None
    if len(raw) > FRAME_LIMIT:
        raise McpError('Dados MCP excedem o limite.')
    return raw


def _clean(value):
    if isinstance(value, str):
        from core.chat_tools import mask_secrets
        return SECRET.sub('[omitido]', mask_secrets(value))
    if isinstance(value, list):
        return [_clean(item) for item in value]
    if isinstance(value, dict):
        return {key: _clean(item) for key, item in value.items()}
    return value


@dataclass(frozen=True)
class ToolPermission:
    name: str
    read_only: bool = True
    resources: dict = field(default_factory=dict)


def _schema_supported(schema, depth=0):
    """Subconjunto explícito, limitado; schema desconhecido não habilita despacho."""
    allowed = {'type', 'properties', 'required', 'additionalProperties', 'items', 'enum',
               'minimum', 'maximum', 'minLength', 'maxLength', 'minItems', 'maxItems',
               'description', 'title', 'default', '$schema'}
    if (depth > 8 or not isinstance(schema, dict) or set(schema) - allowed
            or schema.get('type') not in ('object', 'array', 'string', 'integer', 'number', 'boolean', 'null')):
        return False
    if 'enum' in schema and (not isinstance(schema['enum'], list) or len(schema['enum']) > 100):
        return False
    for key in ('minimum', 'maximum', 'minLength', 'maxLength', 'minItems', 'maxItems'):
        if key in schema and (type(schema[key]) not in (int, float) or not math.isfinite(schema[key])):
            return False
    if schema['type'] == 'object':
        props, required = schema.get('properties', {}), schema.get('required', [])
        if (not isinstance(props, dict) or len(props) > 100 or not isinstance(required, list)
                or any(not isinstance(k, str) or k not in props for k in required)
                or type(schema.get('additionalProperties', True)) is not bool):
            return False
        return all(_schema_supported(v, depth + 1) for v in props.values())
    return schema['type'] != 'array' or _schema_supported(schema.get('items'), depth + 1)


def _validate_arguments(value, schema, depth=0):
    if not _schema_supported(schema, depth):
        raise McpError('Schema MCP usa recursos não suportados pelo validador local.')
    kind = schema['type']
    valid = {'object': isinstance(value, dict), 'array': isinstance(value, list),
             'string': isinstance(value, str), 'integer': type(value) is int,
             'number': type(value) in (int, float), 'boolean': type(value) is bool,
             'null': value is None}[kind]
    if not valid or ('enum' in schema and not any(type(value) is type(v) and value == v for v in schema['enum'])):
        raise McpError('Argumentos não correspondem ao schema MCP.')
    if kind == 'object':
        props = schema.get('properties', {})
        if any(k not in value for k in schema.get('required', [])) or (
                schema.get('additionalProperties') is False and set(value) - set(props)):
            raise McpError('Campos MCP obrigatórios ou adicionais inválidos.')
        for key, item in value.items():
            if key in props:
                _validate_arguments(item, props[key], depth + 1)
    elif kind == 'array':
        if not schema.get('minItems', 0) <= len(value) <= schema.get('maxItems', 1000):
            raise McpError('Quantidade de itens MCP inválida.')
        for item in value:
            _validate_arguments(item, schema['items'], depth + 1)
    elif kind == 'string' and not schema.get('minLength', 0) <= len(value) <= schema.get('maxLength', FRAME_LIMIT):
        raise McpError('Comprimento de argumento MCP inválido.')
    elif kind in ('integer', 'number') and not schema.get('minimum', -math.inf) <= value <= schema.get('maximum', math.inf):
        raise McpError('Número MCP fora dos limites.')


class _Peer:
    def __init__(self, script, digest):
        from core.process_runner import child_environment, _attach_job, CREATE_SUSPENDED
        self.profile = tempfile.TemporaryDirectory(prefix='creative-aix-mcp-client-')
        self.process, self.job = None, None
        self.writer = None
        self.inbox, self.counter = queue.Queue(maxsize=32), 0
        env = child_environment()
        root = Path(self.profile.name)
        env.update(CREATIVE_AIX_DATA_DIR=str(root), CREATIVE_AIX_RELEASE_ID='0' * 64,
                   CREATIVE_AIX_LEARNED_PLANS=str(root / 'memory' / 'learned_plans.json'))
        for key in ('APPDATA', 'LOCALAPPDATA', 'USERPROFILE', 'HOME'):
            folder = root / key.lower()
            folder.mkdir()
            env[key] = str(folder)
        try:
            # Executa os bytes aprovados, sem reabrir o script original depois de iniciar Python.
            approved = script.read_bytes()
            if hashlib.sha256(approved).hexdigest() != digest:
                raise McpError('Script mudou desde a aprovação.')
            snapshot = root / 'approved_server.py'
            snapshot.write_bytes(approved)
            bootstrap = ('import sys; from pathlib import Path; '
                         f'sys.path.insert(0,{str(script.parent)!r}); '
                         f'exec(compile(Path({str(snapshot)!r}).read_bytes(),{str(script)!r},"exec"),'
                         f'{{"__file__":{str(script)!r},"__name__":"__main__"}})')
            self.process = subprocess.Popen([sys.executable, '-c', bootstrap], cwd=str(script.parent), env=env,
                stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                creationflags=(getattr(subprocess, 'CREATE_NO_WINDOW', 0) | CREATE_SUSPENDED) if os.name == 'nt' else 0,
                start_new_session=os.name != 'nt')
            self.job = _attach_job(self.process, max_processes=8)
            self.reader = threading.Thread(target=self._read, daemon=True)
            self.reader.start()
        except Exception:
            self.close()
            raise McpError('Não foi possível iniciar o servidor MCP aprovado.') from None

    def _read(self):
        try:
            while True:
                line = self.process.stdout.readline(FRAME_LIMIT + 1)
                if not line or len(line) > FRAME_LIMIT:
                    raise McpError('Servidor encerrou ou excedeu o limite de mensagem.')
                message = json.loads(line.decode('utf-8'))
                if not isinstance(message, dict) or message.get('jsonrpc') != '2.0':
                    raise McpError('Resposta MCP inválida.')
                if 'id' in message and type(message['id']) not in (str, int):
                    raise McpError('Identificador JSON-RPC inválido.')
                self.inbox.put_nowait(message)
        except Exception:
            try:
                self.inbox.put_nowait(McpError('Resposta MCP inválida, excessiva ou conexão encerrada.'))
            except queue.Full:
                self.process.kill()

    def send(self, method, params=None, *, notification=False):
        self.counter += 1
        message = {'jsonrpc': '2.0', 'method': method}
        if not notification:
            message['id'] = self.counter
        if params is not None:
            message['params'] = params
        self.process.stdin.write(_json(message) + b'\n')
        self.process.stdin.flush()
        return self.counter

    def request(self, method, params=None, *, timeout):
        try:
            until = time.monotonic() + timeout
            sent = queue.Queue(maxsize=1)
            def write():
                try:
                    sent.put_nowait(self.send(method, params))
                except Exception as error:
                    sent.put_nowait(error)
            # Servidor que deixa de ler stdin também precisa respeitar o prazo.
            self.writer = threading.Thread(target=write, daemon=True, name='mcp-send')
            self.writer.start()
            identifier = sent.get(timeout=max(0.001, until - time.monotonic()))
            if isinstance(identifier, Exception):
                raise identifier
            for _ in range(32):
                reply = self.inbox.get(timeout=max(0.001, until - time.monotonic()))
                if isinstance(reply, Exception):
                    raise reply
                if 'id' not in reply:       # notificação é dado; não executa pedidos do servidor
                    continue
                if reply.get('id') != identifier or ('result' in reply) == ('error' in reply):
                    raise McpError('Correlação ou envelope MCP inválido.')
                if 'error' in reply:
                    raise McpError('O servidor recusou a consulta MCP.')
                return reply['result']
            raise McpError('Servidor enviou notificações em excesso.')
        except (OSError, ValueError, queue.Empty):
            raise McpError('Servidor MCP indisponível ou prazo esgotado.') from None

    def close(self):
        process = self.process
        if self.job is not None:
            self.job.Close()
            self.job = None
        elif process is not None and process.poll() is None:
            if os.name == 'nt':
                process.kill()
            else:
                try:
                    os.killpg(process.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
        if process is not None:
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=5)
            if hasattr(self, 'reader'):
                self.reader.join(timeout=2)
            if self.writer is not None:
                self.writer.join(timeout=2)
            for stream in (process.stdin, process.stdout):
                if stream is not None:
                    stream.close()
        self.profile.cleanup()


class McpClientManager:
    """Registro em memória. Só o host com aprovação explícita pode cadastrar ou conceder ferramentas."""
    def __init__(self):
        self._servers, self._lock = {}, threading.RLock()

    def register(self, server_id, script, *, approved=False, permissions=(), timeout=5.0,
                 max_calls=100, expires_in=3600):
        if approved is not True:
            raise ApprovalRequired('Aprovação explícita do servidor pelo host é obrigatória.')
        if not isinstance(server_id, str) or not NAME.fullmatch(server_id):
            raise McpError('Identificador de servidor inválido.')
        path = _plain(script)
        if path.suffix.lower() != '.py' or not path.is_file() or path.stat().st_size > 1024 * 1024:
            raise McpError('Apenas script Python local aprovado de até 1 MiB é admitido.')
        if (type(timeout) not in (int, float) or not math.isfinite(timeout) or not 0.1 <= timeout <= 30
                or type(max_calls) is not int or not 1 <= max_calls <= 1000
                or type(expires_in) not in (int, float) or not math.isfinite(expires_in) or not 1 <= expires_in <= 86400):
            raise McpError('Limites de execução MCP inválidos.')
        grants = {}
        if not isinstance(permissions, (list, tuple)) or len(permissions) > TOOL_LIMIT:
            raise McpError('Permissões de ferramentas inválidas.')
        for permission in permissions:
            if (not isinstance(permission, ToolPermission) or not isinstance(permission.name, str) or not NAME.fullmatch(permission.name)
                    or type(permission.read_only) is not bool or not isinstance(permission.resources, dict)
                    or permission.name in grants):
                raise McpError('Permissão de ferramenta inválida ou repetida.')
            resources = {}
            for argument, roots in permission.resources.items():
                if not isinstance(argument, str) or not NAME.fullmatch(argument) or not isinstance(roots, (list, tuple)) or not roots:
                    raise McpError('Escopo de argumento inválido.')
                resources[argument] = tuple(str(_plain(root)) for root in roots)
            grants[permission.name] = ToolPermission(permission.name, permission.read_only, resources)
        with self._lock:
            if server_id in self._servers and not self._servers[server_id]['revoked']:
                raise McpError('Servidor já cadastrado; revogue antes de substituir.')
            if server_id not in self._servers and len(self._servers) >= 32:
                raise McpError('Limite de servidores MCP cadastrados atingido.')
            self._servers[server_id] = {'script': path, 'digest': hashlib.sha256(path.read_bytes()).hexdigest(),
                'permissions': grants, 'timeout': float(timeout), 'max_calls': max_calls, 'calls': 0,
                'expires': time.monotonic() + expires_in, 'peer': None, 'tools': {}, 'revoked': False,
                'status': 'desconectado', 'last_error': '', 'inflight': False}
        return self.list_servers()

    def _entry(self, server_id):
        if not isinstance(server_id, str) or not NAME.fullmatch(server_id):
            raise McpError('Identificador de servidor inválido.')
        entry = self._servers.get(server_id)
        if entry is None:
            raise McpError('Servidor não autorizado, revogado ou expirado.')
        if entry['revoked'] or time.monotonic() >= entry['expires']:
            self._close(entry)
            entry['status'] = 'nao_autorizado'
            raise McpError('Servidor não autorizado, revogado ou expirado.')
        path = _plain(entry['script'])
        if hashlib.sha256(path.read_bytes()).hexdigest() != entry['digest']:
            self._close(entry)
            entry['status'] = 'incompativel'
            raise McpError('Script mudou desde a aprovação; nova aprovação necessária.')
        return entry

    def connect(self, server_id):
        with self._lock:
            entry = self._entry(server_id)
            if entry['inflight']:
                raise McpError('Uma consulta MCP já está em andamento.')
            self._close(entry)
            if sum(row['peer'] is not None for row in self._servers.values()) >= 8:
                raise McpError('Limite de conexões MCP simultâneas atingido.')
            try:
                peer = entry['peer'] = _Peer(entry['script'], entry['digest'])
                hello = peer.request('initialize', {'protocolVersion': '2025-06-18', 'capabilities': {},
                    'clientInfo': {'name': 'Creative AIx', 'version': '1.0'}}, timeout=entry['timeout'])
                if (not isinstance(hello, dict) or hello.get('protocolVersion') not in ('2024-11-05', '2025-03-26', '2025-06-18')
                        or not isinstance(hello.get('capabilities'), dict)
                        or not isinstance(hello.get('serverInfo'), dict)
                        or not isinstance(hello['serverInfo'].get('name'), str)
                        or not isinstance(hello['serverInfo'].get('version'), str)):
                    raise McpError('Versão MCP incompatível.')
                peer.send('notifications/initialized', notification=True)
                result = peer.request('tools/list', timeout=entry['timeout'])
                tools = result.get('tools') if isinstance(result, dict) else None
                if not isinstance(tools, list) or len(tools) > TOOL_LIMIT:
                    raise McpError('Catálogo MCP inválido ou excessivo.')
                discovered = {}
                for tool in tools:
                    if (not isinstance(tool, dict) or not isinstance(tool.get('name'), str)
                            or not NAME.fullmatch(tool['name']) or tool['name'] in discovered
                            or not isinstance(tool.get('inputSchema'), dict)
                            or not isinstance(tool.get('annotations', {}), dict)):
                        raise McpError('Ferramenta descoberta inválida.')
                    discovered[tool['name']] = tool
                entry['tools'], entry['status'], entry['last_error'] = discovered, 'conectado', ''
            except Exception:
                self._close(entry)
                entry['status'], entry['last_error'] = 'erro', 'Conexão MCP recusada ou indisponível.'
                raise McpError(entry['last_error']) from None
            return self.tools(server_id)

    def tools(self, server_id):
        with self._lock:
            entry = self._entry(server_id)
            return {'trust': 'data', 'tools': [{'name': name,
                'description': SECRET.sub('[omitido]', str(tool.get('description', '')))[:2000],
                'inputSchema': _clean(tool['inputSchema']),
                'schema_supported': _schema_supported(tool['inputSchema']),
                'permitted': name in entry['permissions'] and entry['permissions'][name].read_only
                             and (tool.get('annotations') or {}).get('readOnlyHint') is True
                             and _schema_supported(tool['inputSchema']),
                'read_only': entry['permissions'][name].read_only if name in entry['permissions'] else None,
                'resources': {k: list(v) for k, v in entry['permissions'][name].resources.items()}
                             if name in entry['permissions'] else {}}
                for name, tool in entry['tools'].items()]}

    def health(self, server_id):
        with self._lock:
            entry = self._entry(server_id)
            if entry['peer'] is None:
                return {'ok': False, 'status': entry['status']}
            if entry['inflight']:
                return {'ok': False, 'status': 'ocupado'}
            try:
                entry['peer'].request('ping', timeout=entry['timeout'])
                return {'ok': True, 'status': 'conectado'}
            except McpError:
                self._close(entry)
                entry['status'], entry['last_error'] = 'erro', 'Health check MCP falhou.'
                return {'ok': False, 'status': 'erro'}

    def call(self, server_id, tool, arguments, *, approved=False):
        with self._lock:
            entry = self._entry(server_id)
            if not isinstance(tool, str) or not NAME.fullmatch(tool):
                raise McpError('Nome de ferramenta inválido.')
            permission = entry['permissions'].get(tool)
            descriptor = entry['tools'].get(tool)
            if permission is None or descriptor is None or entry['peer'] is None:
                raise McpError('Ferramenta não conectada ou não autorizada.')
            if entry['inflight']:
                raise McpError('Uma consulta MCP já está em andamento.')
            if permission.read_only and (descriptor.get('annotations') or {}).get('readOnlyHint') is not True:
                raise McpError('Ferramenta sem contrato de leitura compatível com a permissão.')
            if not permission.read_only:
                raise ApprovalRequired('Integrações MCP externas admitem somente leitura; escrita exige contrato próprio no gateway do runtime.')
            if not isinstance(arguments, dict):
                raise McpError('Argumentos MCP precisam ser objeto.')
            _json(arguments)
            _validate_arguments(arguments, descriptor['inputSchema'])
            for argument, roots in permission.resources.items():
                value = arguments.get(argument)
                values = value if isinstance(value, list) else [value]
                if not values or len(values) > 20 or any(not isinstance(item, str) for item in values):
                    raise McpError('Argumento de recurso obrigatório ou inválido.')
                for item in values:
                    path = _plain(item, exists=False)
                    from core.chat_tools import DENIED_DIRS, _SECRET_FILE
                    # Uma raiz aprovada nunca concede envio de caminhos de chaves/credenciais.
                    secret_dirs = DENIED_DIRS - {'appdata'}
                    if any(p.lower() in secret_dirs for p in path.parts) or _SECRET_FILE.fullmatch(path.name):
                        raise McpError('Recurso de credenciais recusado.')
                    allowed = [_plain(root) for root in roots]
                    if not any(path == root or root in path.parents for root in allowed):
                        raise McpError('Recurso fora das raízes aprovadas.')
            if entry['calls'] >= entry['max_calls']:
                raise McpError('Quota MCP esgotada.')
            entry['calls'] += 1                 # despacho incerto também consome a reserva
            entry['inflight'] = True
            peer = entry['peer']
        # A espera não segura o lock do registro: revogar encerra também a consulta corrente.
        try:
            result = peer.request('tools/call', {'name': tool, 'arguments': arguments}, timeout=entry['timeout'])
            if not isinstance(result, dict) or not isinstance(result.get('content'), list):
                raise McpError('Resultado de ferramenta MCP inválido.')
            _json(result)
            cleaned = _clean(result)
            with self._lock:
                if entry['peer'] is not peer or entry['revoked']:
                    raise McpError('Acesso revogado durante a consulta MCP.')
            return {'trust': 'data', 'server': server_id, 'tool': tool, 'result': cleaned}
        except Exception:
            with self._lock:
                if entry['peer'] is peer:
                    self._close(entry)
                    entry['status'], entry['last_error'] = 'erro', 'Consulta MCP interrompida; resultado pode ser incerto.'
            raise McpError('Consulta MCP interrompida; resultado pode ser incerto.') from None
        finally:
            with self._lock:
                entry['inflight'] = False

    @staticmethod
    def _close(entry):
        if entry['peer'] is not None:
            entry['peer'].close()
            entry['peer'] = None
        entry['tools'] = {}

    def disconnect(self, server_id):
        with self._lock:
            entry = self._servers.get(server_id)
            if entry is not None:
                self._close(entry)
                entry['status'] = 'desconectado'

    def revoke(self, server_id):
        with self._lock:
            self.disconnect(server_id)
            if server_id in self._servers:
                self._servers[server_id]['revoked'] = True
                self._servers[server_id]['status'] = 'nao_autorizado'

    def list_servers(self):
        with self._lock:
            for entry in self._servers.values():
                if entry['revoked'] or time.monotonic() >= entry['expires']:
                    self._close(entry)
                    entry['status'] = 'nao_autorizado'
            return [{'id': key, 'script': entry['script'].name, 'status': entry['status'],
                     'calls': entry['calls'], 'max_calls': entry['max_calls'], 'last_error': entry['last_error'],
                     'permissions': sorted(entry['permissions']), 'transport': 'stdio',
                     'permission_details': [{'name': p.name, 'read_only': p.read_only,
                                             'resources': {k: list(v) for k, v in p.resources.items()}}
                                            for p in entry['permissions'].values()],
                     'expires_in': max(0, round(entry['expires'] - time.monotonic())), 'timeout': entry['timeout']}
                    for key, entry in self._servers.items()]


_manager = McpClientManager()


def get_mcp_clients():
    return _manager
