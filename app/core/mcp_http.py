"""Transporte MCP HTTP stateless autenticado, restrito ao loopback.

Não publica o desktop na internet, cria credenciais nem configura túneis. O host
fornece o segredo em memória e, se disponível, SSLContext já configurado. Sem TLS,
o listener só admite loopback para ligação a um proxy/túnel autenticado aprovado.
"""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import hmac
import ipaddress
import json
import socket
import ssl
from threading import BoundedSemaphore, Thread

FRAME_LIMIT = 65536


class McpHttpServer:
    def __init__(self, token, *, host='127.0.0.1', port=0, ssl_context=None, max_requests=1000):
        if (not isinstance(token, str) or not 32 <= len(token) <= 256
                or any(ord(c) < 33 or ord(c) > 126 for c in token)):
            raise ValueError('Autenticação MCP precisa de segredo forte fornecido pelo host.')
        try:
            loopback = ipaddress.ip_address(host).is_loopback
        except ValueError:
            loopback = False
        if not loopback or type(port) is not int or not 0 <= port <= 65535:
            raise ValueError('Listener MCP precisa usar endereço IP de loopback.')
        if type(max_requests) is not int or not 1 <= max_requests <= 10000:
            raise ValueError('Quota HTTP inválida.')
        if ssl_context is not None and not isinstance(ssl_context, ssl.SSLContext):
            raise ValueError('Contexto TLS inválido.')
        self._token, self._requests, self._max = token, 0, max_requests
        self._connections = BoundedSemaphore(8)
        self._thread = None
        owner = self

        class Server(ThreadingHTTPServer):
            daemon_threads = True
            allow_reuse_address = False
            address_family = socket.AF_INET6 if ':' in host else socket.AF_INET

            def process_request(self, request, client_address):
                if not owner._connections.acquire(blocking=False):
                    self.shutdown_request(request)
                    return
                try:
                    super().process_request(request, client_address)
                except Exception:
                    owner._connections.release()
                    raise

            def process_request_thread(self, request, client_address):
                try:
                    super().process_request_thread(request, client_address)
                finally:
                    owner._connections.release()

        class Handler(BaseHTTPRequestHandler):
            protocol_version = 'HTTP/1.1'
            server_version = 'CreativeAIx-MCP'
            sys_version = ''

            def setup(self):
                super().setup()
                self.connection.settimeout(3)

            def log_message(self, *_):
                pass  # Headers, conteúdo e segredos não entram em logs.

            def reply(self, status, payload=None):
                raw = json.dumps(payload, ensure_ascii=False, allow_nan=False).encode('utf-8') if payload is not None else b''
                self.send_response(status)
                self.send_header('Content-Type', 'application/json')
                self.send_header('Content-Length', str(len(raw)))
                self.send_header('Cache-Control', 'no-store')
                self.send_header('X-Content-Type-Options', 'nosniff')
                self.send_header('Connection', 'close')
                self.end_headers()
                if raw:
                    self.wfile.write(raw)
                self.close_connection = True

            def authorized(self):
                # O Host precisa corresponder ao listener; Origin não pode apontar a site externo.
                authority = self.headers.get('Host', '')
                address = f'[{host}]' if ':' in host else host
                allowed = {f'{address}:{self.server.server_port}', f'localhost:{self.server.server_port}'}
                if any(len(self.headers.get_all(name, [])) > 1
                       for name in ('Host', 'Authorization', 'Content-Length', 'Content-Type', 'Origin')):
                    self.reply(400, {'error': 'Headers duplicados recusados.'})
                    return False
                if authority not in allowed:
                    self.reply(403, {'error': 'Host recusado.'})
                    return False
                origin = self.headers.get('Origin')
                scheme = 'https' if ssl_context else 'http'
                if origin is not None and origin not in {f'{scheme}://{name}' for name in allowed}:
                    self.reply(403, {'error': 'Origin recusada.'})
                    return False
                supplied = self.headers.get('Authorization', '')
                if not hmac.compare_digest(supplied.encode(), ('Bearer ' + owner._token).encode()):
                    self.reply(401, {'error': 'Autenticação obrigatória.'})
                    return False
                return True

            def do_GET(self):
                if not self.authorized():
                    return
                if self.path == '/health':
                    self.reply(200, {'ok': True, 'transport': 'streamable-http-stateless', 'scope': 'loopback'})
                else:
                    self.reply(405, {'error': 'Use POST /mcp; streaming SSE não é anunciado.'})

            def do_DELETE(self):
                if self.authorized():
                    self.reply(405, {'error': 'Transporte stateless não mantém sessão HTTP.'})

            def do_POST(self):
                if not self.authorized():
                    return
                if self.path != '/mcp':
                    self.reply(404, {'error': 'Endpoint desconhecido.'})
                    return
                if (self.headers.get('Transfer-Encoding') is not None
                        or self.headers.get('Content-Type', '').split(';')[0].strip() != 'application/json'):
                    self.reply(415, {'error': 'Use JSON com Content-Length delimitado.'})
                    return
                try:
                    size = int(self.headers.get('Content-Length', '0'))
                    if not 1 <= size <= FRAME_LIMIT:
                        self.reply(413, {'error': 'Mensagem acima do limite ou vazia.'})
                        return
                    raw = self.rfile.read(size)
                    if len(raw) != size:
                        raise ValueError()
                    message = json.loads(raw.decode('utf-8'))
                except (ValueError, UnicodeError, OSError):
                    self.reply(400, {'error': 'JSON inválido ou incompleto.'})
                    return
                from mcp_server import PROTOCOL, handle
                version = self.headers.get('MCP-Protocol-Version')
                if version is not None and version not in ('2024-11-05', '2025-03-26', PROTOCOL):
                    self.reply(400, {'error': 'Versão MCP incompatível.'})
                    return
                # Reservar antes do despacho também conta consultas que terminem sem resposta.
                with owner._accounting:
                    if owner._requests >= owner._max:
                        self.reply(429, {'error': 'Quota MCP HTTP esgotada.'})
                        return
                    owner._requests += 1
                try:
                    result = handle(message)
                    self.reply(200 if result is not None else 202, result)
                except Exception:
                    self.reply(500, {'error': 'Consulta MCP indisponível.'})

        from threading import Lock
        self._accounting = Lock()
        self._server = Server((host, port), Handler)
        if ssl_context is not None:
            try:
                self._server.socket = ssl_context.wrap_socket(self._server.socket, server_side=True)
            except Exception:
                self._server.server_close()
                raise

    @property
    def port(self):
        return self._server.server_port

    def start(self):
        if self._thread is not None:
            raise ValueError('Listener já iniciado.')
        self._thread = Thread(target=self._server.serve_forever, daemon=True, name='mcp-loopback')
        self._thread.start()
        return self

    def close(self):
        if self._thread is not None:
            self._server.shutdown()
            self._thread.join(timeout=5)
            self._thread = None
        self._server.server_close()
        self._token = ''

    def __enter__(self):
        return self.start()

    def __exit__(self, *_):
        self.close()
