"""G10: instalação em slots A/B com manifesto assinado, migração de dados com backup, verificação de saúde,
rollback e recuperação depois de queda — testável sem VM, sem certificado e sem rede.

Fluxo de `install`, cada fase gravada no diário (install.json) ANTES de acontecer:
  verified   manifesto conferido (assinatura HMAC, hashes, caminhos, SBOM ligado ao manifesto)
  staged     pacote copiado para o slot INATIVO e conferido de novo depois da cópia
  backed_up  cópia dos dados do usuário em backups/<versão anterior>
  migrated   migrações de esquema aplicadas em ordem (schema atual -> schema do pacote)
  switched   current.json trocado de forma atômica (os.replace) para o slot novo
  healthy    verificação de saúde passou: instalação concluída
Falha em qualquer fase devolve dados e slot ao estado anterior. `recover` termina ou desfaz uma instalação
interrompida por queda, olhando só o diário.

Assinatura: HMAC-SHA256 com chave fornecida por quem chama (nos testes, efêmera). Isso prova integridade e origem
para quem tem a chave; a assinatura pública do instalador (Authenticode) exige certificado do dono e não é
simulada aqui (docs/architecture/capability-release.md).
"""
from __future__ import annotations

import hashlib
import hmac
import json
import os
from pathlib import Path, PurePosixPath
import shutil

if __package__ in (None, ''):
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core import attestation
from core.atomic_io import remove_tree, replace_file

SLOTS = ("A", "B")


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as stream:
        for chunk in iter(lambda: stream.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _canonical(data) -> bytes:
    return json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def _write_json(path: Path, data) -> None:
    tmp = path.with_name(path.name + ".tmp")
    with tmp.open('w', encoding='utf-8') as stream:
        json.dump(data, stream, ensure_ascii=False, indent=1)
        stream.flush()
        os.fsync(stream.fileno())
    replace_file(tmp, path)   # OneDrive/antivírus travam o destino por instantes


def _read_json(path: Path, default=None):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def _version_key(version: str) -> tuple:
    return tuple(int(p) if p.isdigit() else 0 for p in str(version).split("."))


def build_manifest(bundle: Path, version: str, schema: int, sbom: Path | None = None) -> dict:
    files = {PurePosixPath(p.relative_to(bundle)).as_posix(): _sha256(p)
             for p in sorted(Path(bundle).rglob("*")) if p.is_file()}
    return {"version": str(version), "schema": int(schema), "files": files,
            "sbom_sha256": _sha256(sbom) if sbom else ""}


def sign(manifest: dict, key: bytes) -> str:
    return hmac.new(key, _canonical(manifest), hashlib.sha256).hexdigest()


def _safe_rel(rel: str) -> bool:
    path = PurePosixPath(rel)
    return bool(rel) and not path.is_absolute() and ".." not in path.parts and ":" not in rel and "\\" not in rel


def verify_bundle(bundle: Path, manifest: dict, signature: str, key: bytes, sbom: Path | None = None) -> list[str]:
    problems = []
    if not hmac.compare_digest(sign(manifest, key), str(signature or "")):
        problems.append("assinatura inválida")
    files = manifest.get("files") or {}
    for rel, digest in files.items():
        if not _safe_rel(rel):
            problems.append(f"caminho inseguro no manifesto: {rel}")
            continue
        path = Path(bundle) / rel
        if not path.is_file():
            problems.append(f"arquivo ausente: {rel}")
        elif _sha256(path) != digest:
            problems.append(f"hash diferente: {rel}")
    present = {PurePosixPath(p.relative_to(bundle)).as_posix() for p in Path(bundle).rglob("*") if p.is_file()}
    problems += [f"arquivo fora do manifesto: {rel}" for rel in sorted(present - set(files))]
    if manifest.get("sbom_sha256") and (sbom is None or not Path(sbom).is_file()
                                        or _sha256(sbom) != manifest["sbom_sha256"]):
        problems.append("SBOM não corresponde ao manifesto")
    return problems


class InstallError(RuntimeError):
    pass


class Installer:
    def __init__(self, root: Path, key: bytes, *, attest_key: bytes | None = None):
        self.root, self.key, self.attest_key = Path(root), key, attest_key
        self.data, self.journal = self.root / "data", self.root / "install.json"
        self.current_file = self.root / "current.json"
        for name in ("slots/A", "slots/B", "backups", "data"):
            (self.root / name).mkdir(parents=True, exist_ok=True)

    # ── estado ──────────────────────────────────────────────────────
    def current(self) -> dict:
        return _read_json(self.current_file, {"slot": "", "version": "0", "schema": 0})

    def data_schema(self) -> int:
        return int((_read_json(self.data / "schema.json", {}) or {}).get("schema", 0))

    def _phase(self, state: dict, phase: str) -> None:
        state["phase"] = phase
        _write_json(self.journal, state)

    def _attest(self, kind: str, subject: str, facts: dict) -> None:
        attestation.append(self.root / "attestations.jsonl", kind, subject, facts, key=self.attest_key)

    # ── instalação ─────────────────────────────────────────────────
    def install(self, bundle: Path, manifest: dict, signature: str, *, sbom: Path | None = None,
                migrations: dict | None = None, health=None, allow_downgrade: bool = False,
                crash_after: str = "") -> dict:
        if _read_json(self.journal, {}).get("phase") not in (None, "healthy", "reverted"):
            raise InstallError("Há uma instalação interrompida: rode recover() antes.")
        problems = verify_bundle(bundle, manifest, signature, self.key, sbom)
        if problems:
            raise InstallError("Pacote recusado: " + "; ".join(problems[:5]))
        before = self.current()
        if not allow_downgrade and _version_key(manifest["version"]) <= _version_key(before["version"]):
            raise InstallError("Versão igual ou anterior à instalada: use rollback().")
        if self.data_schema() > manifest["schema"]:
            raise InstallError("Os dados estão num esquema mais novo que o pacote suporta.")
        missing = [n for n in range(self.data_schema() + 1, manifest["schema"] + 1) if n not in (migrations or {})]
        if missing:
            raise InstallError(f"Falta migração para o esquema {missing[0]}.")
        target = "B" if before["slot"] == "A" else "A"
        state = {"from": before, "to": {"slot": target, "version": manifest["version"], "schema": manifest["schema"],
                                         "manifest": attestation.digest(manifest)}}
        self._phase(state, "verified")
        slot = self.root / "slots" / target
        try:
            remove_tree(slot)
            shutil.copytree(bundle, slot)
            again = verify_bundle(slot, manifest, signature, self.key, sbom)
            if again:
                raise InstallError("Cópia para o slot divergiu: " + again[0])
            self._phase(state, "staged")
            backup = self.root / "backups" / before["version"]
            remove_tree(backup)
            shutil.copytree(self.data, backup)
            self._phase(state, "backed_up")
            if crash_after == "backed_up":
                raise SystemExit("queda simulada")
            for n in range(self.data_schema() + 1, manifest["schema"] + 1):
                migrations[n](self.data)
                _write_json(self.data / "schema.json", {"schema": n})
            self._phase(state, "migrated")
            if crash_after == "migrated":
                raise SystemExit("queda simulada")
            _write_json(self.current_file, state["to"])
            self._phase(state, "switched")
            if crash_after == "switched":
                raise SystemExit("queda simulada")
            if health is not None and not health(self.root / "slots" / target, self.data):
                raise InstallError("Verificação de saúde falhou depois da troca.")
        except SystemExit:
            raise                                          # queda: o diário fica como estava; recover() decide
        except Exception as error:
            self._revert(state)
            raise InstallError(f"Instalação desfeita: {error}") from error
        self._phase(state, "healthy")
        self._attest("instalacao", manifest["version"], {"slot": target, "manifesto": state["to"]["manifest"],
                                                         "anterior": before["version"]})
        return state["to"]

    def _revert(self, state: dict) -> None:
        before = state["from"]
        backup = self.root / "backups" / before["version"]
        if state.get("phase") in ("backed_up", "migrated", "switched") and backup.is_dir():
            remove_tree(self.data)
            shutil.copytree(backup, self.data)
        if before.get("slot"):
            _write_json(self.current_file, before)
        else:
            self.current_file.unlink(missing_ok=True)
        self._phase(state, "reverted")
        self._attest("reversao_instalacao", state["to"]["version"], {"restaurada": before["version"]})

    def recover(self) -> str:
        """Depois de uma queda: instalação que não chegou a 'healthy' é desfeita (dados e slot anteriores)."""
        state = _read_json(self.journal, None)
        if not state or state.get("phase") in ("healthy", "reverted"):
            return "nada a recuperar"
        self._revert(state)
        return "instalação interrompida desfeita"

    def rollback(self) -> dict:
        """Volta explicitamente para a versão anterior à última instalação concluída (slot e dados)."""
        state = _read_json(self.journal, None)
        if not state or state.get("phase") != "healthy" or not state["from"].get("slot"):
            raise InstallError("Não há instalação concluída com versão anterior para restaurar.")
        if self.current().get("version") != state["to"]["version"]:
            raise InstallError("A versão ativa mudou desde a instalação; rollback recusado.")
        state["phase"] = "switched"                       # reaproveita a reversão completa
        self._revert(state)
        return self.current()

# Distribuição pública v2: RSA-PSS no verificador PowerShell e seletor único de código/dados.
# Installer acima conserva o contrato HMAC de desenvolvimento; os launchers usam somente esta classe.
import base64
from contextlib import contextmanager
import re
import stat
import subprocess
import sys
import uuid
import zipfile


def _plain(path: Path, *, directory=False) -> Path:
    path = Path(os.path.abspath(path))
    if str(path).startswith(('\\\\', '//')):
        raise InstallError('Use armazenamento local.')
    for part in (path, *path.parents):
        if part.exists() or part.is_symlink():
            info = part.lstat()
            if stat.S_ISLNK(info.st_mode) or getattr(info, 'st_file_attributes', 0) & 0x400:
                raise InstallError('Redirecionamento de filesystem recusado.')
    if path.exists():
        info = path.stat()
        if directory and not path.is_dir():
            raise InstallError('Diretório esperado.')
        if not directory and (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1):
            raise InstallError('Arquivo especial ou hardlink recusado.')
    return path


def _rel(value: str) -> str:
    if not isinstance(value, str) or not _safe_rel(value) or value != PurePosixPath(value).as_posix():
        raise InstallError('Caminho relativo inválido.')
    reserved = {'CON', 'PRN', 'AUX', 'NUL', *(f'COM{i}' for i in range(1, 10)), *(f'LPT{i}' for i in range(1, 10))}
    for part in value.split('/'):
        if (not part or part in ('.', '..') or part[-1] in ' .'
                or any(ord(c) < 32 or c in '<>"|?*' for c in part)
                or part.split('.')[0].upper() in reserved or part.lower().startswith('.env')):
            raise InstallError('Nome de arquivo inseguro.')
    return value


def _strict_json(path: Path, default=None):
    path = _plain(path)
    if not path.exists():
        return default
    if path.stat().st_size > 16 * 1024 * 1024:
        raise InstallError('JSON excede o limite.')
    try:
        def pairs(items):
            result = {}
            for key, value in items:
                if key in result:
                    raise ValueError('chave duplicada')
                result[key] = value
            return result
        return json.loads(path.read_text(encoding='utf-8'), object_pairs_hook=pairs,
                          parse_constant=lambda value: (_ for _ in ()).throw(ValueError('número inválido')))
    except (ValueError, UnicodeError) as error:
        raise InstallError('JSON ilegível ou ambíguo.') from error


def _tree(root: Path) -> dict:
    _plain(root, directory=True)
    result = {}
    todo = [root]
    while todo:
        directory = todo.pop()
        for path in sorted(directory.iterdir()):
            _plain(path, directory=path.is_dir())
            if path.is_dir():
                todo.append(path)
            else:
                rel = _rel(path.relative_to(root).as_posix())
                result[rel] = _sha256(path)
    if len({r.casefold() for r in result}) != len(result):
        raise InstallError('Nomes de arquivos colidem no Windows.')
    return result


class AuthenticatedDistribution:
    """Instalação offline sob raiz explícita, com dados em gerações independentes do código.

    O bootstrap, interpretador e pin público precisam de custódia aprovada fora do pacote.
    O contrato signed-managed-directory-v1 obriga o aplicativo assinado a usar CREATIVE_AIX_DATA_DIR.
    Este contrato não redireciona por mágica pastas pessoais do desktop legado.
    """
    def __init__(self, root: Path, public_modulus: bytes, trust_sha256: str, *, powershell='pwsh',
                 verifier: Path | None = None, python: Path | None = None):
        if (len(public_modulus) < 256 or len(public_modulus) > 1024
                or hashlib.sha256(public_modulus).hexdigest() != trust_sha256.lower()):
            raise InstallError('Chave pública não corresponde à confiança aprovada.')
        self.root = _plain(root, directory=True)
        self.root.mkdir(parents=True, exist_ok=True)
        self.modulus, self.pin = public_modulus, trust_sha256.lower()
        self.powershell = powershell
        self.verifier = _plain(verifier or Path(__file__).resolve().parents[2] / 'scripts/release_slots.ps1')
        self.python = _plain(python or Path(sys.executable))
        for name in ('releases', 'generations', 'data'):
            _plain(self.root / name, directory=True).mkdir(exist_ok=True)
        self.selector = self.root / 'distribution.json'
        self.journal = self.root / 'transaction.json'

    @contextmanager
    def _lease(self):
        lock = _plain(self.root / 'distribution.lock')
        with lock.open('a+b') as stream:
            stream.seek(0)
            if lock.stat().st_size == 0:
                stream.write(b'0')
                stream.flush()
            stream.seek(0)
            try:
                if os.name == 'nt':
                    import msvcrt
                    msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
                else:
                    import fcntl
                    fcntl.flock(stream.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            except OSError as error:
                raise InstallError('Outra instalação ou execução mantém o armazenamento ocupado.') from error
            try:
                yield
            finally:
                stream.seek(0)
                if os.name == 'nt':
                    msvcrt.locking(stream.fileno(), msvcrt.LK_UNLCK, 1)
                else:
                    fcntl.flock(stream.fileno(), fcntl.LOCK_UN)

    def _save(self, path: Path, value):
        _plain(path)
        # Não reutiliza um nome temporário previsível que poderia apontar para outro recurso.
        tmp = path.with_name(uuid.uuid4().hex + '.tmp')
        try:
            with tmp.open('x', encoding='utf-8') as stream:
                json.dump(value, stream, ensure_ascii=False, allow_nan=False)
                stream.flush()
                os.fsync(stream.fileno())
            replace_file(tmp, path)
        finally:
            tmp.unlink(missing_ok=True)

    def _current(self):
        state = _strict_json(self.selector, {'active': None, 'previous': None, 'highest': 0})
        if (not isinstance(state, dict) or set(state) != {'active', 'previous', 'highest'}
                or type(state['highest']) is not int or state['highest'] < 0):
            raise InstallError('Seletor de distribuição inválido.')
        for selected in (state['active'], state['previous']):
            if selected is None:
                continue
            if (not isinstance(selected, dict) or set(selected) != {'release', 'generation', 'schema'}
                    or not re.fullmatch(r'[a-f0-9]{64}', str(selected['release']))
                    or not re.fullmatch(r'[a-f0-9]{32}', str(selected['generation']))
                    or type(selected['schema']) is not int or selected['schema'] < 0):
                raise InstallError('Vínculo de código/dados inválido.')
        return state

    def inspect(self, package: Path):
        package = _plain(package, directory=True)
        for name in ('manifest.json', 'manifest.sig', 'release.zip', 'sbom.json'):
            if not _plain(package / name).is_file():
                raise InstallError('Pacote de distribuição incompleto.')
        command = [self.powershell, '-NoProfile', '-NonInteractive', '-File', str(self.verifier),
                   '-Operation', 'Inspect', '-PackageDirectory', str(package),
                   '-PublicModulusBase64', base64.b64encode(self.modulus).decode(), '-TrustSha256', self.pin]
        result = subprocess.run(command, capture_output=True, text=True, timeout=30)
        if result.returncode:
            raise InstallError('Verificador RSA-PSS recusou o pacote.')
        authenticated = json.loads(result.stdout)
        manifest = _strict_json(package / 'manifest.json')
        if (authenticated.get('manifest') != manifest or authenticated.get('id') != _sha256(package / 'manifest.json')
                or manifest.get('schema') != 2 or manifest.get('data_contract') != 'signed-managed-directory-v1'
                or type(manifest.get('data_schema')) is not int or not 0 <= manifest['data_schema'] <= 100
                or not re.fullmatch(r'[0-9]+\.[0-9]+\.[0-9]+', str(manifest.get('version', '')))):
            raise InstallError('Contrato de distribuição autenticada incompatível.')
        _rel(manifest.get('entrypoint'))
        health = manifest.get('health', {})
        _rel(health.get('entrypoint'))
        if (not manifest['entrypoint'].endswith('.py') or not health['entrypoint'].endswith('.py')
                or type(health.get('timeout_seconds')) is not int or not 1 <= health['timeout_seconds'] <= 120):
            raise InstallError('Contrato de execução/saúde inválido.')
        self._validate_migrations(manifest)
        sbom_bytes = (package / 'sbom.json').read_bytes()
        if (hashlib.sha256(sbom_bytes).hexdigest() != manifest['sbom_sha256']
                or _sha256(package / 'release.zip') != manifest['sha256']):
            raise InstallError('Pacote mudou após a verificação RSA-PSS.')
        sbom = json.loads(sbom_bytes)
        if (sbom.get('bomFormat') != 'CycloneDX' or sbom.get('specVersion') != '1.5'
                or sbom.get('metadata', {}).get('lifecycles') != [{'phase': 'post-build'}]):
            raise InstallError('SBOM deve inventariar os arquivos finais.')
        files = {}
        for row in sbom.get('components', []):
            if row.get('type') != 'file':
                continue
            rel = _rel(row.get('name'))
            hashes = row.get('hashes')
            if rel == 'sbom.json' or rel in files or not isinstance(hashes, list) or len(hashes) != 1:
                raise InstallError('Inventário final ambíguo.')
            value = hashes[0]
            if value.get('alg') != 'SHA-256' or not re.fullmatch('[a-f0-9]{64}', str(value.get('content'))):
                raise InstallError('Hash de arquivo inválido no SBOM.')
            files[rel] = value['content']
        if not files or manifest['entrypoint'] not in files or health['entrypoint'] not in files:
            raise InstallError('SBOM não cobre os pontos de entrada.')
        if len({r.casefold() for r in [*files, 'sbom.json']}) != len(files) + 1:
            raise InstallError('Colisão de nomes no SBOM.')
        return {'id': authenticated['id'], 'manifest': manifest, 'files': files}

    @staticmethod
    def _validate_migrations(manifest):
        migrations = manifest.get('migrations')
        if not isinstance(migrations, list) or len(migrations) != manifest['data_schema']:
            raise InstallError('Histórico de migração incompleto.')
        for number, migration in enumerate(migrations):
            if (set(migration) != {'from', 'to', 'operations'} or type(migration['from']) is not int
                    or type(migration['to']) is not int or migration['from'] != number or migration['to'] != number + 1
                    or not isinstance(migration['operations'], list) or len(migration['operations']) > 100):
                raise InstallError('Migração precisa ser declarativa e sequencial.')
            for op in migration['operations']:
                if not isinstance(op, dict) or op.get('op') not in ('json_set_default', 'json_rename_key'):
                    raise InstallError('Operação de migração não permitida.')
                rel = _rel(op.get('path'))
                if rel == 'schema.json' or not rel.endswith('.json'):
                    raise InstallError('Migração só altera documentos JSON de dados.')
                expected = {'op', 'path', 'key', 'value'} if op['op'] == 'json_set_default' else {'op', 'path', 'key', 'to'}
                if set(op) != expected or not isinstance(op['key'], str) or not 1 <= len(op['key']) <= 80:
                    raise InstallError('Campos de migração inválidos.')
                if op['op'] == 'json_rename_key' and (not isinstance(op['to'], str) or not 1 <= len(op['to']) <= 80):
                    raise InstallError('Destino de migração inválido.')
                if op['op'] == 'json_set_default' and len(_canonical(op['value'])) > 16384:
                    raise InstallError('Valor de migração excede o limite.')

    def _content(self, package: Path, info):
        expected = {**info['files'], 'sbom.json': info['manifest']['sbom_sha256']}
        if _tree(package / 'content') != expected:
            raise InstallError('Arquivos extraídos divergem do pacote/SBOM autenticado.')

    def _extract(self, package: Path, info):
        target = package / 'content'
        target.mkdir()
        expected = {**info['files'], 'sbom.json': info['manifest']['sbom_sha256']}
        with zipfile.ZipFile(package / 'release.zip') as archive:
            members = archive.infolist()
            if len(members) > 10000 or sum(m.file_size for m in members) > 512 * 1024 * 1024:
                raise InstallError('ZIP excede os limites de extração.')
            seen = set()
            for member in members:
                rel = _rel(member.filename)
                mode = member.external_attr >> 16
                if (member.is_dir() or stat.S_ISLNK(mode) or (stat.S_IFMT(mode) not in (0, stat.S_IFREG))
                        or rel.casefold() in seen or rel not in expected or member.flag_bits & 1):
                    raise InstallError('Entrada de ZIP insegura, repetida ou fora do SBOM.')
                seen.add(rel.casefold())
                path = target / rel
                path.parent.mkdir(parents=True, exist_ok=True)
                with archive.open(member) as source, path.open('xb') as output:
                    shutil.copyfileobj(source, output)
                    output.flush()
                    os.fsync(output.fileno())
        self._content(package, info)

    def _selected(self, selection, *, highest=None):
        package = self.root / 'releases' / selection['release']
        info = self.inspect(package)
        if info['id'] != selection['release'] or info['manifest']['data_schema'] != selection['schema']:
            raise InstallError('Seletor diverge do manifesto assinado.')
        if highest is not None and info['manifest']['sequence'] > highest:
            raise InstallError('Sequência ativa excede a registrada.')
        self._content(package, info)
        data = _plain(self.root / 'generations' / selection['generation'], directory=True)
        if not data.is_dir() or self._schema(data) != selection['schema']:
            raise InstallError('Geração de dados incompatível ou ausente.')
        _tree(data)
        return package / 'content', data, info

    @staticmethod
    def _schema(data):
        value = _strict_json(data / 'schema.json', {'schema': 0})
        if not isinstance(value, dict) or set(value) != {'schema'} or type(value['schema']) is not int or value['schema'] < 0:
            raise InstallError('Esquema de dados inválido.')
        return value['schema']

    def _phase(self, journal, phase):
        journal['phase'] = phase
        self._save(self.journal, journal)

    def _idle(self):
        journal = _strict_json(self.journal)
        if journal and journal.get('phase') not in ('healthy', 'reverted'):
            raise InstallError('Transação interrompida; execute Recover antes de iniciar.')

    def install(self, package: Path, *, crash_after=''):
        with self._lease():
            self._idle()
            info = self.inspect(package)
            manifest = info['manifest']
            before = self._current()
            if manifest['sequence'] <= before['highest']:
                raise InstallError('Sequência antiga ou já consumida.')
            source = self.root / 'data'
            if before['active']:
                _, source, _ = self._selected(before['active'], highest=before['highest'])
            initial_schema = self._schema(source)
            if initial_schema > manifest['data_schema']:
                raise InstallError('Downgrade de esquema recusado.')
            backup = _tree(source)
            selection = {'release': info['id'], 'generation': uuid.uuid4().hex, 'schema': manifest['data_schema']}
            after = {'active': selection, 'previous': before['active'], 'highest': manifest['sequence']}
            journal = {'before': before, 'after': after, 'backup': backup,
                       'backup_schema': initial_schema, 'initial': not bool(before['active'])}
            self._phase(journal, 'staging')
            try:
                slot = self.root / 'releases' / info['id']
                if slot.exists():
                    staged = self.inspect(slot)
                    if staged['id'] != info['id']:
                        raise InstallError('Identidade do slot existente divergiu.')
                    self._content(slot, staged)
                else:
                    stage = self.root / 'releases' / ('stage-' + uuid.uuid4().hex)
                    stage.mkdir()
                    for name in ('manifest.json', 'manifest.sig', 'release.zip', 'sbom.json'):
                        shutil.copyfile(_plain(Path(package) / name), stage / name)
                    staged = self.inspect(stage)
                    if staged['id'] != info['id']:
                        raise InstallError('Pacote mudou durante a cópia.')
                    self._extract(stage, staged)
                    os.replace(stage, slot)
                self._phase(journal, 'staged')
                if crash_after == 'staged':
                    raise SystemExit('queda de fixture')
                generation = self.root / 'generations' / selection['generation']
                shutil.copytree(source, generation)
                if _tree(generation) != backup or _tree(source) != backup:
                    raise InstallError('Dados mudaram durante o backup.')
                self._phase(journal, 'backed_up')
                if crash_after == 'backed_up':
                    raise SystemExit('queda de fixture')
                for migration in manifest['migrations'][initial_schema:]:
                    for op in migration['operations']:
                        path = generation / op['path']
                        data = _strict_json(path, {})
                        if not isinstance(data, dict):
                            raise InstallError('Migração esperava um objeto JSON.')
                        if op['op'] == 'json_set_default':
                            data.setdefault(op['key'], op['value'])
                        else:
                            if op['key'] not in data or op['to'] in data:
                                raise InstallError('Renomeação de dados ambígua.')
                            data[op['to']] = data.pop(op['key'])
                        path.parent.mkdir(parents=True, exist_ok=True)
                        self._save(path, data)
                    self._save(generation / 'schema.json', {'schema': migration['to']})
                if manifest['data_schema'] == 0:
                    self._save(generation / 'schema.json', {'schema': 0})
                self._phase(journal, 'migrated')
                if crash_after == 'migrated':
                    raise SystemExit('queda de fixture')
                self._save(self.selector, after)
                self._phase(journal, 'switched')
                if crash_after == 'switched':
                    raise SystemExit('queda de fixture')
                code, data, checked = self._selected(selection, highest=after['highest'])
                health = checked['manifest']['health']
                if self._run(code / health['entrypoint'], code, data, info['id'], health['timeout_seconds']) != 0:
                    raise InstallError('Verificação de saúde recusou a instalação.')
                self._selected(selection, highest=after['highest'])
                self._phase(journal, 'healthy')
                return after
            except Exception as error:
                self._restore(journal)
                raise InstallError('Instalação desfeita: ' + str(error)) from error

    def _restore(self, journal):
        before, after = journal['before'], journal['after']
        current = self._current()
        # A gravação atômica pode ter ocorrido antes da atualização da fase do diário.
        if current not in (before, after):
            expected = {**before, 'previous': None, 'highest': after['highest']}
            if current != expected:
                raise InstallError('Seletor mudou fora da transação; recuperação bloqueada.')
        source = self.root / 'data'
        if before['active']:
            _, source, _ = self._selected(before['active'], highest=before['highest'])
        if _tree(source) != journal['backup'] or self._schema(source) != journal['backup_schema']:
            raise InstallError('Backup anterior divergiu; restauração bloqueada.')
        self._phase(journal, 'reverting')
        self._save(self.selector, {**before, 'previous': None, 'highest': after['highest']})
        self._phase(journal, 'reverted')
        return self._current()

    def recover(self):
        with self._lease():
            journal = _strict_json(self.journal)
            if not journal or journal.get('phase') in ('healthy', 'reverted'):
                return self._current()
            return self._restore(journal)

    def rollback(self):
        with self._lease():
            journal = _strict_json(self.journal)
            state = self._current()
            if (not journal or journal.get('phase') != 'healthy' or state != journal['after']
                    or not journal['before']['active']):
                raise InstallError('Não há instalação concluída correspondente para reverter.')
            return self._restore(journal)

    def status(self):
        with self._lease():
            self._idle()
            state = self._current()
            if state['active']:
                self._selected(state['active'], highest=state['highest'])
            return state

    def launch(self):
        with self._lease():
            self._idle()
            state = self._current()
            if not state['active']:
                raise InstallError('Nenhuma distribuição autenticada instalada.')
            code, data, info = self._selected(state['active'], highest=state['highest'])
            return self._run(code / info['manifest']['entrypoint'], code, data, info['id'])

    def _run(self, entrypoint, code, data, release, timeout=None):
        # Sem interpolação de shell, sem herdar chaves de API ou PYTHONPATH do chamador.
        env = {key: os.environ[key] for key in ('SystemRoot', 'WINDIR', 'TEMP', 'TMP') if key in os.environ}
        env.update({'CREATIVE_AIX_DATA_DIR': str(data), 'CREATIVE_AIX_RELEASE_ID': release,
                    'PYTHONNOUSERSITE': '1', 'PYTHONDONTWRITEBYTECODE': '1', 'PYTHONUTF8': '1'})
        child = subprocess.Popen([str(self.python), '-B', str(entrypoint)], cwd=code, env=env,
                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        job = None
        try:
            if os.name == 'nt':
                job = _child_job(child)
            return child.wait(timeout=timeout)
        except BaseException:
            child.kill()
            child.wait()
            raise
        finally:
            if job:
                import ctypes
                from ctypes import wintypes
                close = ctypes.WinDLL('kernel32').CloseHandle
                close.argtypes = [wintypes.HANDLE]
                close(job)


def _child_job(child):
    """Filhos encerram junto com o supervisor; falha de associação bloqueia a execução."""
    import ctypes
    from ctypes import wintypes

    class Basic(ctypes.Structure):
        _fields_ = [('a', ctypes.c_int64), ('b', ctypes.c_int64), ('flags', wintypes.DWORD),
                    ('c', ctypes.c_size_t), ('d', ctypes.c_size_t), ('e', wintypes.DWORD),
                    ('f', ctypes.c_size_t), ('g', wintypes.DWORD), ('h', wintypes.DWORD)]

    class Extended(ctypes.Structure):
        _fields_ = [('basic', Basic), ('io', ctypes.c_uint64 * 6), ('sizes', ctypes.c_size_t * 4)]

    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    kernel.CreateJobObjectW.restype = wintypes.HANDLE
    kernel.SetInformationJobObject.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
    kernel.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    job = kernel.CreateJobObjectW(None, None)
    limits = Extended()
    limits.basic.flags = 0x2000
    if (not job or not kernel.SetInformationJobObject(job, 9, ctypes.byref(limits), ctypes.sizeof(limits))
            or not kernel.AssignProcessToJobObject(job, int(child._handle))):
        if job:
            kernel.CloseHandle(job)
        raise InstallError('Não foi possível vincular a vida do processo ao supervisor.')
    return job


def distribution_main(argv=None):
    import argparse
    parser = argparse.ArgumentParser(description='Distribuição autenticada offline do Creative AIx.')
    parser.add_argument('--operation', required=True, choices=('Install', 'Launch', 'Rollback', 'Recover', 'Status'))
    parser.add_argument('--store', type=Path, required=True)
    public = parser.add_mutually_exclusive_group(required=True)
    public.add_argument('--public-modulus', type=Path)
    public.add_argument('--public-modulus-base64')
    parser.add_argument('--trust-sha256', required=True)
    parser.add_argument('--package', type=Path)
    parser.add_argument('--powershell', default='pwsh')
    args = parser.parse_args(argv)
    modulus = (_plain(args.public_modulus).read_bytes() if args.public_modulus else
               base64.b64decode(args.public_modulus_base64, validate=True))
    manager = AuthenticatedDistribution(args.store, modulus, args.trust_sha256, powershell=args.powershell)
    if args.operation == 'Install':
        if args.package is None:
            raise InstallError('Informe o pacote assinado.')
        result = manager.install(args.package)
    elif args.operation == 'Launch':
        return manager.launch()
    else:
        result = getattr(manager, args.operation.lower())()
    print(json.dumps(result, ensure_ascii=True))
    return 0


if __name__ == '__main__':
    # Execução direta pelo bootstrap, antes de carregar qualquer código do pacote.
    try:
        raise SystemExit(distribution_main())
    except (InstallError, OSError, ValueError, subprocess.SubprocessError) as error:
        print(str(error), file=sys.stderr)
        raise SystemExit(1)
