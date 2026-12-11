"""Critérios derivados do pedido, sem autoridade para conceder acesso."""
import os
import re
from dataclasses import dataclass
from pathlib import Path

from core.step_runtime import verified_success
from core.verification import classify, file_identity


@dataclass(frozen=True)
class Goal:
    original: str
    intent: str
    resource: str
    expected: str
    criteria: tuple[str, ...]
    roots: tuple[str, ...]
    constraints: tuple[str, ...] = ("policy", "approved_scope", "complete")
    sources: tuple[str, ...] = ()
    destination: str = ""

    def step_coverage_error(self, agent, steps):
        """Critério prévio apenas para o contrato de leitura explícita."""
        if self.intent == 'native_file':
            from core.native_workflows import compile_request
            request = compile_request(self.original)
            actual = [{'action': s.get('action'), 'params': s.get('params')} for s in steps if isinstance(s, dict)]
            return '' if request and agent == 'FILE' and actual == request['steps'] else 'O plano não cobre exatamente as operações de arquivo pedidas.'
        if self.intent == "deliver_artifact" and agent in ("CODE", "DATA"):
            from core.document_artifact import DOCUMENT_FORMATS, formats_of
            wanted = formats_of(self.expected)

            def produces(fmt):
                action = "create_workbook" if fmt == "xlsx" else "create_document" if fmt in DOCUMENT_FORMATS else ""
                return bool(action) and any((step.get("action") == action and (
                    action != "create_document" or ((step.get("params") or {}).get("format") or "pdf") == fmt)) or (
                    fmt in ("pdf", "docx") and step.get("action") == "create_source_report"
                    and ((step.get("params") or {}).get("format") or "pdf") == fmt) for step in steps)
            missing = [fmt for fmt in wanted if not produces(fmt)] if wanted else [self.expected or "?"]
            if missing:
                return "O plano não produz o formato solicitado: " + ", ".join(m.upper() for m in missing)
        if self.intent != "read_file" or Path(self.resource).suffix.lower() != ".txt":
            return ""
        substantive = [step for step in steps if step.get("action") != "wait"]
        if agent == "FILE" and len(substantive) == 1 and substantive[0].get("action") == "read_file":
            path = (substantive[0].get("params") or {}).get("path")
            if isinstance(path, str) and Path(path).is_absolute() and (
                    os.path.normcase(os.path.normpath(path)) == os.path.normcase(os.path.normpath(self.resource))):
                return ""
        return "O plano não cobre a leitura integral do arquivo indicado no pedido."

    @classmethod
    def parse(cls, task, roots=()):
        roots = tuple(map(str, roots))
        read = re.fullmatch(r'(?:leia|ler)(?: integralmente)?(?: o arquivo)? "([^"\r\n]+)"[.]?', task.strip(), re.I)
        if read and Path(read[1]).is_absolute():
            return cls(task, "read_file", read[1], "texto UTF-8 integral",
                       ("same_resource", "stable_text", "eof"), roots)
        web = re.fullmatch(r'(?:leia|ler) a página "(https?://[^"\s]+)"[.]?', task.strip(), re.I)
        if web:
            return cls(task, "read_web", web[1], "texto da página aberta",
                       ("same_url", "observed_text"), roots)
        from core.native_workflows import compile_request
        native = compile_request(task)
        if native:
            return cls(task, 'native_file', native['bindings'][0], native['contract'],
                       ('exact_requested_steps', 'current_policy', 'independent_postconditions'), roots)
        from core.document_workbook import request
        document = request(task)
        if document:
            return cls(task, "document_workbook", document[0], "planilha de contagens",
                       ("stable_source", "line_count", "word_count", "reopened_cells"), roots)
        from core.document_artifact import requested_format
        artifact_format = requested_format(task)
        if artifact_format:
            sources, destination = [], ''
            for match in re.finditer(r'"([^"\r\n]+)"', task):
                value = match[1]
                if Path(value).is_absolute():
                    if re.search(r'\b(?:salv\w*|grav\w*|destino|export\w*)[^"\r\n]{0,50}$', task[:match.start()], re.I):
                        destination = value
                    else:
                        sources.append(value)
            from core.artifact_export import requested_destination
            destination = requested_destination(task, destination)
            return cls(task, "deliver_artifact", "", artifact_format,
                       ("correct_format", "content_verified", "accessible_delivery"), roots,
                       sources=tuple(dict.fromkeys(sources)), destination=destination)
        return cls(task, "open", "", task, (), roots)


@dataclass(frozen=True)
class Outcome:
    success: bool
    verified: bool
    goal_verified: bool
    evidence_level: int
    outcome: str


def receipt(row):
    import hashlib
    import json
    fields = ("action", "success", "verified", "status", "evidence_level", "complete",
              "independent_check", "run_id", "outcome", "dry_run", "result", "artifacts")
    encoded = json.dumps([row.get(k) for k in fields], default=str, ensure_ascii=True)
    return hashlib.sha256(encoded.encode()).digest()


def assess(run, success, *, skipped=False, stop_reason=None):
    rows = run.evidence
    # Falha de nó substituído por GraphPatch aceito continua no registro e nos recibos, mas não decide o resultado
    superseded = getattr(run, "superseded", None) or set()
    live = [r for r in rows if r.get("graph_node") not in superseded] if superseded else rows
    meaningful = [r for r in live if r.get("action") != "wait"]
    ok = success is True and all(r.get("success") is True for r in live)
    delivery_missing = False
    if run.contract.intent == "deliver_artifact":
        from core.document_artifact import formats_of
        files = [path for row in rows for path in (row.get("artifacts") or {}).get("files", [])]
        # Pedido com vários formatos ("PDF e Word"): cada um precisa de um arquivo presente
        delivery_missing = not run.dry_run and not all(any(
            isinstance(path, str) and Path(path).suffix.lower() == "." + fmt and Path(path).is_file()
            for path in files) for fmt in formats_of(run.contract.expected) or [run.contract.expected])
        if not run.dry_run and run.contract.destination:
            from core.artifact_export import proven as exported
            delivery_missing = delivery_missing or not exported(run)
        ok = ok and not delivery_missing
    independent = ok and not (skipped or run.dry_run) and verified_success(live)
    independent = independent and run._receipts == [receipt(row) for row in rows]
    goal = run.contract
    proven = False
    if independent and goal.original == run.goal:
        if goal.intent == "read_file" and len(meaningful) == 1:
            row = meaningful[0]
            check = row.get("independent_check") or {}
            proven = (row.get("action") == "read_file" and check.get("complete") is True
                      and check.get("identity") is not None
                      and check["identity"] == file_identity(goal.resource))
        elif goal.intent == "document_workbook":
            proven = run.document_goal == goal
        elif goal.intent == 'native_file':
            from core.native_workflows import proven_goal
            proven = proven_goal(run)
    if (ok and run.document_reconciled and goal.intent == "document_workbook"
            and run.document_goal == goal and not (skipped or run.dry_run)):
        independent = proven = True
    if ok and run.verified_read_batch and not (skipped or run.dry_run):
        independent = proven = True
    level = min((r.get("evidence_level", 0) for r in meaningful), default=int(ok))
    statuses = {classify(r) for r in live}
    if not ok and stop_reason in {"action_limit", "budget_limit", "timeout"}:
        statuses.add(stop_reason)
    state = ("uncertain" if "uncertain" in statuses else
             "partial" if skipped or delivery_missing or "partial" in statuses else
             "cancelled" if run.cancelled() else
             "timeout" if "timeout" in statuses else
             "policy_stop" if "policy_stop" in statuses else
             "budget_limit" if "budget_limit" in statuses else
             "action_limit" if "action_limit" in statuses else
             "failed" if not ok else "simulated" if run.dry_run else
             "objective" if proven else "verified" if independent else
             "observed" if level == 2 else "operational")
    return Outcome(ok, independent, proven, 4 if proven else 3 if independent else min(level, 2), state)


def admit(task, subtasks, run):
    """Rotas completas exigem prova da execução atual. Flags históricas não bastam."""
    if (run is None or not run.task_id or run.interrupted() or task != run.contract.original
            or not run.schedule or not run.schedule.complete or not run.schedule.matches(subtasks)
            or any(r.get("run_id") != run.task_id for r in run.evidence)):
        return False
    agents = tuple(s.get("agent") for s in subtasks)
    expected = {"read_file": ("FILE",), "document_workbook": ("FILE", "DATA"), 'native_file': ('FILE',)}
    return agents == expected.get(run.contract.intent) and assess(run, True).goal_verified
