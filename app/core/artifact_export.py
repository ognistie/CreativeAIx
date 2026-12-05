"""Entrega de documento no destino pedido (G7): "salve o PDF na área de trabalho", "grave em "C:\\...\\Relatórios"".

O documento nasce sempre no armazenamento gerenciado (core/document_artifact.py, com recibo SHA-256). A cópia para o
destino pedido é um efeito separado, decidido em código:
  - destino só vem do PEDIDO da pessoa: caminho absoluto entre aspas depois de salvar/gravar/exportar, ou uma pasta
    conhecida dita em linguagem natural (área de trabalho, documentos, downloads...). Nunca de texto lido;
  - pasta precisa existir, ser local (sem caminho de rede), sem link/junção no caminho e fora das pastas do sistema;
  - criação exclusiva: nunca sobrescreve; se o nome existe, usa "nome (2).pdf" até um teto;
  - pós-condição: o arquivo no destino é relido e precisa ter o mesmo tamanho e SHA-256 do recibo. Se não tiver,
    o arquivo que esta função criou é apagado e a entrega fica sem comprovação.
"""
from __future__ import annotations

import hashlib
import os
from pathlib import Path
import re

from core.paths import _ALIASES, _norm, is_network_path, known_folder

MAX_SUFFIX = 20
_VERB = r"(?:salv|grav|export|coloc|guard|deix|entreg|mand)\w*"
_INTERNAL = ("appdata",)        # pastas internas de apps (inclui Inicializar/Startup)
_SYSTEM = ("windows", "program files", "program files (x86)", "programdata", "$recycle.bin", "system volume information")


class ExportRefused(ValueError):
    """Destino recusado antes de qualquer gravação."""


def requested_destination(task: str, quoted: str = "") -> str:
    """Pasta pedida pela pessoa. `quoted` é o caminho absoluto já extraído pelo contrato (core/goal.py)."""
    if quoted:
        return quoted
    # Caminho absoluto sem aspas logo depois do verbo ("salve em C:\Relatorios\2026"): vai até o primeiro espaço;
    # pasta com espaço no nome precisa de aspas (senão "C:\Meus" viraria o destino).
    bare = re.search(rf"\b{_VERB}\b[^.;\n\"]{{0,60}}?\b(?:na|no|em|para|pra|pro)\s+(?:a\s+)?(?:pasta\s+)?"
                     r"([A-Za-z]:\\[^\s\"'<>|;,?*]*)", task or "", re.I)
    if bare:
        return bare[1].rstrip(".")
    text = _norm(task or "")
    for alias in sorted(_ALIASES, key=len, reverse=True):
        # "salve na área de trabalho", "e grava em documentos", "exporta pra pasta downloads"
        if re.search(rf"\b{_VERB}\b[^.;\n]{{0,60}}?\b(?:na|no|em|para|pra|pro|dentro de)\s+(?:a\s+|o\s+|minha\s+|meu\s+|"
                     rf"meus\s+|minhas\s+)?(?:pasta\s+(?:de\s+|da\s+|do\s+)?)?{re.escape(alias)}\b", text):
            return known_folder(_ALIASES[alias])
    return ""


def check_destination(folder: str) -> Path:
    if not folder or is_network_path(folder):
        raise ExportRefused("Destino de rede ou vazio recusado.")
    path = Path(os.path.expandvars(os.path.expanduser(folder)))
    if not path.is_absolute():
        raise ExportRefused("Destino precisa ser um caminho absoluto.")
    from core.resumable_reads import _plain_source
    if not _plain_source(path):
        raise ExportRefused("Destino com link ou redirecionamento no caminho.")
    if not path.is_dir():
        raise ExportRefused("A pasta de destino não existe.")
    parts = [part.lower() for part in path.parts[1:]]
    if parts and parts[0] in _SYSTEM:
        raise ExportRefused("Pasta do sistema não recebe documentos.")
    if any(part in _INTERNAL for part in parts):
        raise ExportRefused("Pasta interna de aplicativos não recebe documentos.")
    return path


def _digest(path: Path) -> tuple[int, str]:
    digest, size = hashlib.sha256(), 0
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1 << 20), b""):
            digest.update(chunk)
            size += len(chunk)
    return size, digest.hexdigest()


def export(source: str, folder: str, record: dict, *, should_stop=lambda: False, on_allocate=lambda proof: None) -> dict:
    """Copia o artefato gerenciado para a pasta pedida. -> prova da entrega (caminho, tamanho, sha256)."""
    target_dir = check_destination(folder)
    from core.verification import file_identity
    directory_identity = file_identity(str(target_dir))[:4]
    source = Path(source)
    source_identity = file_identity(str(source))
    size, digest = _digest(source)
    if size != record.get("size") or digest != record.get("sha256"):
        raise ExportRefused("O artefato gerenciado não confere com o recibo; nada foi copiado.")
    stem, suffix = source.stem, source.suffix
    for attempt in range(1, MAX_SUFFIX + 1):
        name = f"{stem}{suffix}" if attempt == 1 else f"{stem} ({attempt}){suffix}"
        target = target_dir / name
        if should_stop():
            raise ExportRefused("Entrega cancelada antes da gravação.")
        try:
            if (check_destination(folder) != target_dir
                    or file_identity(str(target_dir))[:4] != directory_identity):
                raise ExportRefused('A pasta de destino mudou antes da publicação.')
            stream = target.open("xb")                  # criação exclusiva: nunca sobrescreve
        except FileExistsError:
            continue
        allocated = os.fstat(stream.fileno())
        identity = [allocated.st_dev, allocated.st_ino, allocated.st_mode]
        proof = {'path': str(target), 'size': size, 'sha256': digest, 'artifact_id': record.get('artifact_id'),
                 'file_identity': identity, 'directory_identity': list(directory_identity),
                 'method': 'exclusive_create_sha256'}
        try:
            # Prova da criação exclusiva, durável ANTES de escrever conteúdo no alvo.
            on_allocate(proof)
            with stream, source.open("rb") as origin:
                info = os.fstat(origin.fileno())
                if (source_identity is None or (info.st_dev, info.st_ino) != source_identity[1:3]
                        or file_identity(str(source)) != source_identity):
                    raise ExportRefused('A origem mudou antes da cópia.')
                for chunk in iter(lambda: origin.read(1 << 20), b""):
                    stream.write(chunk)
                stream.flush()
                os.fsync(stream.fileno())
            copied = _digest(target)
            after = file_identity(str(target))
            if (after is None or list(after[1:4]) != identity
                    or file_identity(str(source)) != source_identity
                    or file_identity(str(target_dir))[:4] != directory_identity
                    or check_destination(folder) != target_dir):
                raise ExportRefused('Identidade da publicação mudou durante a cópia.')
        except BaseException:
            stream.close()
            current = file_identity(str(target))
            if current and list(current[1:4]) == identity:
                target.unlink(missing_ok=True)
            raise
        if copied != (size, digest):
            target.unlink(missing_ok=True)
            raise ExportRefused("A cópia no destino não confere com o recibo; foi removida.")
        return proof
    raise ExportRefused(f"Já existem {MAX_SUFFIX} arquivos com esse nome no destino.")


def deliver(run, artifacts: dict, *, ledger, task_id: str, should_stop=lambda: False, root=None) -> list[dict]:
    """Entrega no destino do contrato cada documento do formato pedido. Intenção durável antes da cópia."""
    from core.document_artifact import resolve_artifact
    from core.document_artifact import formats_of
    folder = run.contract.destination
    expected = tuple("." + fmt for fmt in formats_of(run.contract.expected))
    check_destination(folder)                           # recusa antes de qualquer intenção gravada
    proofs = []
    for record in (artifacts or {}).get("documents") or []:
        if not isinstance(record, dict) or not str(record.get("name", "")).lower().endswith(expected):
            continue
        source = resolve_artifact(str(record.get("artifact_id", "")), str(record.get("session", "")), root=root)
        previous = [event for event in ledger.events(task_id) if event.get('type') == 'note'
                    and event.get('kind') == 'artifact_exported' and event.get('artifact_id') == record.get('artifact_id')]
        if previous:
            saved = previous[-1]
            target = Path(saved.get('path', ''))
            if (target.parent != Path(folder) or not target.is_file()
                    or _digest(target) != (record.get('size'), record.get('sha256'))):
                raise ExportRefused('Entrega anterior mudou; reconciliação necessária antes de nova cópia.')
            proofs.append({key: saved[key] for key in ('path', 'size', 'sha256', 'artifact_id', 'method')})
            continue
        prior = reconcile(ledger, task_id, folder, record)
        if prior is not None:                           # entrega anterior interrompida já está no destino
            ledger.note(task_id, "artifact_exported", **prior)
            proofs.append(prior)
            continue
        ledger.effect(task_id, "export-" + record["artifact_id"], "intent", agent="CODE", action="export_artifact",
                      kind="write", session_id=record["session"], policy="destino pedido; criação exclusiva")
        def allocated(proof):
            ledger._write(task_id, {'type': 'note', 'kind': 'artifact_export_allocated', **proof}, required=True)
        proof = export(str(source), folder, record, should_stop=should_stop, on_allocate=allocated)
        ledger.note(task_id, "artifact_exported", **proof)
        proofs.append(proof)
    return proofs


def reconcile(ledger, task_id: str, folder: str, record: dict):
    """Reconcilia somente o arquivo criado exclusivamente por esta operação, com identidade persistida."""
    action = "export-" + str(record.get("artifact_id", ""))
    events = ledger.events(task_id)
    intended = any(e.get("type") == "effect" and e.get("action_id") == action and e.get("phase") == "intent"
                   for e in events)
    noted = any(e.get("type") == "note" and e.get("kind") == "artifact_exported"
                and e.get("artifact_id") == record.get("artifact_id") for e in events)
    if not intended or noted:
        return None
    from core.verification import file_identity
    allocations = [e for e in events if e.get('type') == 'note' and e.get('kind') == 'artifact_export_allocated'
                   and e.get('artifact_id') == record.get('artifact_id')]
    if len(allocations) != 1:
        raise ExportRefused('Exportação incerta sem recibo único de criação; revisão supervisionada necessária.')
    allocation = allocations[0]
    target_dir = check_destination(folder)
    path = Path(allocation.get('path', ''))
    identity = file_identity(str(path))
    if (path.parent != target_dir or identity is None
            or list(identity[1:4]) != allocation.get('file_identity')
            or list(file_identity(str(target_dir))[:4]) != allocation.get('directory_identity')
            or _digest(path) != (record.get('size'), record.get('sha256'))
            or file_identity(str(path)) != identity):
        raise ExportRefused('Exportação incerta sem identidade e conteúdo íntegros; nenhuma cópia repetida.')
    return {**{k: allocation[k] for k in ('path', 'size', 'sha256', 'artifact_id', 'file_identity', 'directory_identity')},
            'method': 'reconciled_after_crash'}


def proven(run) -> bool:
    """O destino pedido recebeu um arquivo de CADA formato pedido, e ele ainda é o mesmo que foi conferido."""
    from core.document_artifact import formats_of
    wanted = formats_of(run.contract.expected)
    delivered = set()
    for proof in getattr(run, "exported", None) or []:
        path = Path(proof.get("path", ""))
        suffix = path.suffix.lower().lstrip(".")
        if suffix in wanted and path.is_file():
            try:
                if _digest(path) == (proof.get("size"), proof.get("sha256")):
                    delivered.add(suffix)
            except OSError:
                continue
    return bool(wanted) and delivered == set(wanted)
