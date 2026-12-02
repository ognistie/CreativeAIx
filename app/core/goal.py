"""Critérios derivados do pedido, sem autoridade para conceder acesso."""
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


def assess(run, success, *, skipped=False):
    rows = run.evidence
    meaningful = [r for r in rows if r.get("action") != "wait"]
    ok = success is True and all(r.get("success") is True for r in rows)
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
    level = min((r.get("evidence_level", 0) for r in meaningful), default=int(ok))
    statuses = {classify(r) for r in rows}
    state = ("uncertain" if "uncertain" in statuses else
             "partial" if skipped or "partial" in statuses else
             "cancelled" if run.cancelled() else
             "timeout" if "timeout" in statuses else
             "policy_stop" if "policy_stop" in statuses else
             "budget_limit" if "budget_limit" in statuses else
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
