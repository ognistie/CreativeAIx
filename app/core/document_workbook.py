"""Objetivo delimitado do Maestro: resumir um documento UTF-8 em uma planilha."""
import hashlib
import json
import os
import stat
import re
import uuid
from pathlib import Path
import sqlite3
from core.budget_journal import BudgetDenied

from core.action_policy import authorize
from core.artifact_builder import build_workbook
from core.automation_files import FileActions, expand
from core.paths import is_network_path
from core.read_checkpoint import _exclusive
from core.task_ledger import LedgerUnavailable
from core.composed_runtime import Stage, execute_graph
from core.verification import bounded_content, file_identity, independent_check
from core.resumable_reads import _plain_source


def request(text):
    match = re.fullmatch(r'/planilha-documento "([^"\r\n]+)"(?: --retomar (doc-[a-f0-9]{32}))?', text.strip())
    if match:
        return match.groups()
    natural = re.fullmatch(r'(?:crie|gere) uma planilha de contagens (?:do arquivo|de) "([^"\r\n]+)" com retomada[.]?',
                           text.strip(), re.IGNORECASE)
    return (natural[1], None) if natural else None


def plan():
    return {"analysis": "Contar linhas e palavras do documento e criar uma planilha em Documentos/AI Farm Agent.",
            "fast_path": "document_workbook", "subtasks": [
                {"agent": "FILE", "task": "Ler e conferir o documento indicado"},
                {"agent": "DATA", "task": "Gerar e conferir a planilha de contagens", "depends_on": 1}]}


def execute(run, ledger, source, *, session, resume=None, notify=lambda _: None):
    """O lease cobre leitura, checkpoint e publicação. Uma intenção pendente só é aceita com prova do artefato publicado."""
    if run.contract.intent == "document_workbook" and request(run.contract.original) != (source, resume):
        raise PermissionError("Origem ou retomada diferente do pedido.")
    path = Path(source)
    if (run.dry_run or not ledger.enabled or not path.is_absolute() or is_network_path(source)
            or path.suffix.lower() != ".txt" or ".." in path.parts or not _plain_source(path)
            or Path(expand(source)) != path or ":" in str(path)[len(path.drive):]):
        raise ValueError("Use um documento .txt local com caminho absoluto e registro habilitado.")
    token = resume or "doc-" + uuid.uuid4().hex
    if not re.fullmatch(r"doc-[a-f0-9]{32}", token):
        raise ValueError("Identificador de retomada inválido.")
    binding = hashlib.sha256(json.dumps([str(path), session, "document-workbook-v1"]).encode()).hexdigest()
    params = {"path": str(path)}
    def inspect():
        if not _plain_source(path):
            raise LedgerUnavailable("O caminho do documento foi redirecionado.")
        if authorize("FILE", run.goal, "read_file", params, file_scope=[path.parent]):
            raise PermissionError("Documento fora do escopo.")
        identity = file_identity(str(path))
        if not identity or identity[4] > 4999 or not _plain_source(path):
            raise ValueError("Documento indisponível ou maior que 4999 bytes.")
        return list(identity[1:]), bounded_content(str(path))

    def record(kind, **data):
        ledger._write(token, {"type": kind, **data}, required=True)

    def step(agent, action, args, call):
        # Uma reserva sem resultado continua consumida após queda do processo.
        if len(reservations) >= parent_limit or reservations.count(agent) >= child_limits[agent]:
            raise LedgerUnavailable("Orçamento de ações do objetivo ou da subtarefa esgotado.")
        record("document_reservation", agent=agent)
        reservations.append(agent)
        result = run.execute_step(agent, action, args, call, adaptive=False,
                                  authorize_patch=lambda _: False, allow_directory=lambda _: False)
        if result.get("evidence_level") != 3:
            raise ValueError(f"A etapa {agent} ficou sem conferência independente.")
        run.evidence.append(result)
        return result

    with _exclusive(ledger, token):
        events = ledger.events(token, strict=True) if resume else []
        if resume:
            kinds = [e["type"] for e in events]
            if (not events or kinds[0] != "document_goal" or events[0].get("binding") != binding
                    or any(kind not in ("document_goal", "document_read", "document_reservation",
                                        "document_stage", "document_publish_intent", "document_completed") for kind in kinds)
                    or kinds.count("document_goal") != 1 or kinds.count("document_read") > 1
                    or kinds.count("document_stage") > 1 or kinds.count("document_publish_intent") > 1
                    or kinds.count("document_completed") > 1
                    or ("document_completed" in kinds and (kinds[-1] != "document_completed"
                                                           or "document_publish_intent" not in kinds))
                    or ("document_stage" in kinds and kinds[-1] not in ("document_publish_intent", "document_completed"))):
                raise LedgerUnavailable("Retomada recusada: escopo diferente, tarefa encerrada ou publicação incerta.")
            ledger._seq[token] = max(event["seq"] for event in events)
        elif ledger._path(token).exists():
            raise LedgerUnavailable("Identificador já utilizado.")
        else:
            record("document_goal", binding=binding, action_limit=min(run.max_actions, 4))
        child_limits = {"FILE": 2, "DATA": 2}
        limit = events[0].get("action_limit") if events else min(run.max_actions, 4)
        legacy_read = events and "action_limit" not in events[0] and any(e["type"] == "document_read" for e in events)
        if legacy_read:
            limit = 2  # Uma leitura já concluída; só resta uma publicação.
        if type(limit) is not int or not 1 <= limit <= 4:
            raise LedgerUnavailable("Checkpoint sem orçamento verificável; revise antes de iniciar nova tarefa.")
        parent_limit = min(limit, run.max_actions)
        reservations = [e.get("agent") for e in events if e["type"] == "document_reservation"]
        if legacy_read:
            reservations.insert(0, "FILE")
        if any(agent not in child_limits for agent in reservations):
            raise LedgerUnavailable("Reserva inválida no checkpoint.")
        if run.journal is None and not legacy_read:
            run.task_id = token
            try:
                run.bind_budget_journal(ledger.root, {"actions": 2}, persist_deadline=False, actions_limit=limit)
            except (BudgetDenied, sqlite3.Error) as error:
                raise LedgerUnavailable("Orçamento do checkpoint indisponível.") from error
        notify(token)
        identity, digest = inspect()
        if not digest or run.interrupted():
            raise ValueError("Leitura interrompida antes da execução.")
        def read_document(_):
            saved = next((e for e in events if e["type"] == "document_read"), None)
            if saved:
                if saved["identity"] != identity or saved["digest"] != digest:
                    raise LedgerUnavailable("Documento alterado desde o checkpoint.")
                counts = saved["counts"]
                if (not isinstance(counts, list) or len(counts) != 2
                        or any(type(value) is not int or not 0 <= value <= 4999 for value in counts)):
                    raise LedgerUnavailable("Contagens inválidas no checkpoint.")
                return counts
            read = step("FILE", "read_file", params, FileActions()._read_file)
            if inspect() != (identity, digest):
                raise LedgerUnavailable("Documento alterado durante a extração.")
            text = read["result"]
            counts = [len(text.splitlines()), len(text.split())]
            record("document_read", identity=identity, digest=digest, counts=counts)
            return counts

        intent = next((event for event in events if event["type"] == "document_publish_intent"), None)
        if intent and not any(event["type"] == "document_read" for event in events):
            raise LedgerUnavailable("Não há leitura confirmada para a publicação registrada.")

        def write_workbook(inputs):
            rows = [["Linhas", "Palavras"], inputs[1]]
            args = {"manifest": {"name": "ResumoDocumento", "sheets": [{"title": "Resumo", "rows": rows}]}}

            from core.artifact_builder import _default_root
            from core.learned_plans import planner_version

            root = _default_root()
            if not root.is_absolute() or is_network_path(str(root)) or not _plain_source(root):
                raise LedgerUnavailable("Destino de publicação indisponível ou redirecionado.")
            folder = root / f"ResumoDocumento-{token[4:]}"
            target = folder / "ResumoDocumento.xlsx"
            artifacts = {"folder": str(folder), "files": [str(target)]}

            def output_root():
                current = file_identity(str(root)) if _plain_source(root) else None
                if not current or not stat.S_ISDIR(current[3]):
                    raise LedgerUnavailable("Identidade da pasta de publicação indisponível.")
                return list(current[:4])

            def check_authority():
                if authorize("DATA", run.goal, "create_workbook", args) or run.interrupted():
                    raise PermissionError("Criação ou conferência da planilha não autorizada.")
                if inspect() != (identity, digest):
                    raise LedgerUnavailable("Documento mudou antes da conferência da publicação.")

            def matches(receipt, file):
                if not _plain_source(file):
                    return False
                before = file_identity(str(file))
                result = {"artifacts": {"files": [str(file)]}}
                return (before is not None and list(before[1:5]) == receipt.get("file_identity")
                        and bounded_content(str(file)) == receipt.get("content")
                        and (independent_check("create_workbook", args, result) or {}).get("ok") is True
                        and file_identity(str(file)) == before)

            if intent:
                check_authority()
                if (intent.get("policy") != planner_version() or intent.get("root_identity") != output_root()
                        or not isinstance(intent.get("content"), str) or not matches(intent, target)):
                    raise LedgerUnavailable("Publicação incerta. A planilha não pôde ser reconciliada; nenhuma gravação foi repetida.")
                run.document_reconciled = True
                return {"artifacts": artifacts}

            def publish(effective):
                check_authority()
                root.mkdir(exist_ok=True)
                bound_root = output_root()
                staging = root / f".{token}-staging"
                if os.path.lexists(folder) or os.path.lexists(staging):
                    raise LedgerUnavailable("Já existe uma publicação ou preparação neste identificador.")
                record("document_stage")
                staging.mkdir()
                built = build_workbook(effective["manifest"], root=staging)
                staged_files = built.get("artifacts", {}).get("files", [])
                if len(staged_files) != 1:
                    raise LedgerUnavailable("Planilha preparada sem artefato único.")
                staged = Path(staged_files[0])
                if staged.parent.parent != staging or staged.name != target.name or not _plain_source(staged):
                    raise LedgerUnavailable("Planilha preparada fora da pasta autorizada.")
                with staged.open("r+b") as stream:
                    os.fsync(stream.fileno())
                identity_staged = file_identity(str(staged))
                receipt = {"root_identity": bound_root, "policy": planner_version(),
                           "file_identity": list(identity_staged[1:5]) if identity_staged else None,
                           "content": bounded_content(str(staged))}
                if not receipt["content"] or not matches(receipt, staged):
                    raise LedgerUnavailable("Planilha preparada sem conferência independente.")
                check_authority()
                if output_root() != bound_root:
                    raise LedgerUnavailable("A pasta de publicação mudou durante a preparação.")
                record("document_publish_intent", **receipt)
                folder.mkdir()
                if not _plain_source(folder) or output_root() != bound_root or not matches(receipt, staged):
                    raise LedgerUnavailable("Destino ou arquivo preparado mudou antes da publicação.")
                # Um link no mesmo volume publica o arquivo completo sem substituir um alvo existente.
                os.link(staged, target)
                if not matches(receipt, target):
                    raise LedgerUnavailable("Publicação sem evidência íntegra.")
                staged.unlink()
                staged.parent.rmdir()
                staging.rmdir()
                return {"success": True, "verified": True, "result": "Planilha publicada.", "artifacts": artifacts}

            try:
                return step("DATA", "create_workbook", args, publish)
            except Exception as error:
                if any(e["type"] in ("document_stage", "document_publish_intent") for e in ledger.events(token, strict=True)):
                    raise LedgerUnavailable(f"Publicação de resultado incerto ({token}). Use a retomada para conferir.") from error
                raise

        results = execute_graph(run, plan()["subtasks"],
                                (Stage((read_document,), read_only=True), Stage((write_workbook,))))
        counts, output = results[1], results[2]
        # Reconfere o objetivo original, inclusive os valores reconstruídos do checkpoint.
        final_text = None
        if inspect() == (identity, digest):
            with path.open(encoding="utf-8") as stream:
                final_text = stream.read(5000)
        if (final_text is None or [len(final_text.splitlines()), len(final_text.split())] != counts
                or inspect() != (identity, digest)):
            raise LedgerUnavailable("Resultado publicado com origem divergente; confira a planilha.")
        if not any(event["type"] == "document_completed" for event in events):
            record("document_completed", evidence_level=4, reconciled=run.document_reconciled)
        run.document_goal = run.contract
        return {"task_id": token, "evidence_level": 4, "artifacts": output["artifacts"]}
