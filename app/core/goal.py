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
        if self.intent == "deliver_artifact" and agent in ("CODE", "DATA"):
            expected_action = {"pdf": "create_document", "docx": "create_document",
                               "xlsx": "create_workbook"}.get(self.expected)
            if not expected_action or not any((step.get("action") == expected_action and (
                    expected_action != "create_document"
                    or ((step.get("params") or {}).get("format") or "pdf") == self.expected)) or (
                    self.expected in ("pdf", "docx") and step.get("action") == "create_source_report"
                    and ((step.get("params") or {}).get("format") or "pdf") == self.expected) for step in steps):
                return "O plano não produz o formato solicitado: " + self.expected.upper()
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
    meaningful = [r for r in rows if r.get("action") != "wait"]
    ok = success is True and all(r.get("success") is True for r in rows)
    delivery_missing = False
    if run.contract.intent == "deliver_artifact":
        expected = "." + run.contract.expected
        files = [path for row in rows for path in (row.get("artifacts") or {}).get("files", [])]
        delivery_missing = not run.dry_run and not any(isinstance(path, str) and Path(path).suffix.lower() == expected
                                   and Path(path).is_file() for path in files)
        delivery_missing = delivery_missing or (not run.dry_run and bool(run.contract.destination))
        ok = ok and not delivery_missing
    independent = ok and not (skipped or run.dry_run) and verified_success(rows)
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
    if (ok and run.document_reconciled and goal.intent == "document_workbook"
            and run.document_goal == goal and not (skipped or run.dry_run)):
        independent = proven = True
    if ok and run.verified_read_batch and not (skipped or run.dry_run):
        independent = proven = True
    level = min((r.get("evidence_level", 0) for r in meaningful), default=int(ok))
    statuses = {classify(r) for r in rows}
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
    expected = {"read_file": ("FILE",), "document_workbook": ("FILE", "DATA")}
    return agents == expected.get(run.contract.intent) and assess(run, True).goal_verified
