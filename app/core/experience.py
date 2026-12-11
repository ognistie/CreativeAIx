"""Experiência episódica derivada do runtime; não concede autoridade nem promove workflows."""
from __future__ import annotations

import json
from math import isfinite

SCHEMA_VERSION = 1
MAX_STEPS = 100
MAX_NODES = 40


def _text(value, cap=600):
    from core.chat_tools import mask_secrets
    from agents.memory_agent import _redact_pii
    return _redact_pii(mask_secrets(str(value or "")))[0][:cap]


def _number(value):
    return value if type(value) in (int, float) and isfinite(value) and value >= 0 else None


def build_experience(entry: dict, records: list, *, run=None) -> dict:
    """Flags históricas não são prova: só o RunContext atual e seus recibos vinculam o objetivo."""
    from core.goal import assess, receipt
    from core.run_context import RunContext
    bound = (isinstance(run, RunContext) and records is run.evidence
             and bool(run.task_id) and entry.get("id") == run.task_id
             and entry.get("task") == run.goal and not run.dry_run
             and not entry.get("dry_run"))
    integrity = bound and run._receipts == [receipt(row) for row in records]
    outcome = assess(run, entry.get("success") is True) if integrity else None
    objective = bool(outcome and outcome.goal_verified and not run.interrupted())
    independent = bool(outcome and outcome.verified and not run.interrupted())
    metrics = entry.get("metrics") if isinstance(entry.get("metrics"), dict) else {}
    usage = {key: _number(metrics.get(key)) for key in (
        "api_calls", "input_tokens", "output_tokens", "cache_read_tokens",
        "cache_write_tokens", "tokens_est", "llm_ms")}
    usage["cost_usd"] = (_number(metrics.get("cost_usd"))
                         if metrics.get("cost_known") is True else None)
    usage["cost_known"] = metrics.get("cost_known") is True
    subtasks = entry.get("subtasks") if isinstance(entry.get("subtasks"), list) else []
    nodes = []
    for i, sub in enumerate(subtasks[:MAX_NODES], 1):
        if not isinstance(sub, dict):
            continue
        deps = (list(run.schedule.nodes[i - 1].predecessors)
                if bound and run.schedule and i <= len(run.schedule.nodes) else
                [sub["depends_on"]] if type(sub.get("depends_on")) is int else [])
        nodes.append({"node": i, "agent": _text(sub.get("agent"), 24),
                      "objective": _text(sub.get("task")), "depends_on": deps})
    evidence = []
    for i, row in enumerate(records[:MAX_STEPS], 1):
        if not isinstance(row, dict):
            continue
        check = row.get("independent_check")
        check = check if isinstance(check, dict) else {}
        evidence.append({
            "step": i, "node": row.get("graph_node") if type(row.get("graph_node")) is int else None,
            "action": _text(row.get("action"), 64), "success": row.get("success") is True,
            "status": _text(row.get("outcome") or row.get("status"), 40),
            "evidence_level": row.get("evidence_level") if type(row.get("evidence_level")) is int else 0,
            "verifier": _text(check.get("method"), 80),
            "complete": check.get("complete") is True,
            "receipt_sha256": receipt(row).hex() if integrity else None,
        })
    contract = run.contract if bound else None
    runtime = run.runtime if bound else None
    return {
        "schema_version": SCHEMA_VERSION, "trust": "data",
        "run_id": _text(entry.get("id"), 100), "session_id": _text(entry.get("session_id"), 100),
        "objective": _text(entry.get("task"), 1200), "category": contract.intent if contract else "unknown",
        "learning_state": "CANDIDATE" if objective else "OBSERVED",
        "operational_success": entry.get("success") is True,
        "objective_verified": objective, "independently_verified": independent,
        "evidence_level": outcome.evidence_level if outcome else 0,
        "receipt_integrity": bool(integrity), "executable": False,
        "nodes": nodes, "evidence": evidence,
        "truncated": len(records) > MAX_STEPS or len(subtasks) > MAX_NODES,
        "postconditions": list(contract.criteria) if contract else [],
        "recovery": {"retries": runtime.retries if runtime else 0,
                     "replans": runtime.replans if runtime else 0,
                     "recovered": runtime.recovered if runtime else 0},
        "usage": usage, "duration_ms": _number(entry.get("duration_ms")),
        "lesson": ("Objetivo conferido no recurso; reutilização exige contrato e qualificação próprios."
                   if objective else "Não promover procedimento sem comprovar o objetivo."),
    }


def render_experience(experience: dict) -> str:
    """Representação legível e estruturada, sem conteúdo dos arquivos ou parâmetros executáveis."""
    state = "comprovado" if experience["objective_verified"] else "não comprovado"
    return "\n".join([
        "## Experiência operacional", "",
        f"Objetivo {state}. Estado do aprendizado: {experience['learning_state']}.",
        "Registro de dados; não é autorização nem workflow executável.", "",
        "~~~json", json.dumps(experience, ensure_ascii=False, indent=2), "~~~", "",
    ])

