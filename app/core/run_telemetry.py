"""G0/G1: telemetria da execução sem conteúdo — recusas classificadas, matriz requisito → nó → evidência e
amostra de recursos do processo.

Nada aqui decide permissão: as políticas continuam em core/action_policy.py, core/action_risk.py e
core/plan_validator.py. Este módulo só NOMEIA o motivo de uma recusa (para contar e comparar execuções) e mostra,
para cada requisito do contrato (core/goal.Goal), quais nós do grafo produziram evidência e de que nível.
"""
from __future__ import annotations

import re
import unicodedata

# Ordem importa: o primeiro padrão que casar decide. Motivos sem categoria ficam "outro" e aparecem no relatório.
REFUSAL_KINDS = (
    ("cancelado", r"^cancelad|interrompid"),
    ("tempo", r"^timeout$|passou de \d+|tempo esgotado"),
    ("offline", r"modo offline"),
    ("ferramenta_nao_autorizada", r"ferramenta \w+ nao autorizada|aceita apenas ferramentas"),
    ("atalho_bloqueado", r"atalho bloqueado"),
    ("confirmacao", r"confirma"),
    ("escopo", r"caminho de rede|fora do escopo|nao vou inferir um escopo|origem do relatorio|raiz inteira|"
               r"caminhos devem ser absolutos|pattern deve ser"),
    ("formato", r"formato"),
    ("provedor_invalido", r"endpoint de conformidade invalido"),
    ("orcamento", r"orcamento|custo|preco|token|reserva|limite de saida|janela|contexto local|contagem exata|"
                  r"entradas visuais|limites locais|gateways compativeis"),
    ("alvo_mudou", r"\bmudou\b|foco|alvo indisponivel|elemento do efeito"),
    ("plano_invalido", r"operacao invalida|parametro obrigatorio|de 1 a 40 operacoes|plano"),
    ("dado_nao_confiavel", r"injec|instrucao (?:da|de) (?:pagina|nota|arquivo)|conteudo nao confiavel"),
)
_COMPILED = tuple((kind, re.compile(pattern)) for kind, pattern in REFUSAL_KINDS)


def _fold(text: str) -> str:
    text = unicodedata.normalize("NFKD", str(text or "").casefold())
    return "".join(c for c in text if not unicodedata.combining(c)).strip()


def classify_refusal(reason: str) -> str:
    folded = _fold(reason)
    if not folded:
        return "sem_motivo"
    for kind, pattern in _COMPILED:
        if pattern.search(folded):
            return kind
    return "outro"


def refusal_summary(reasons) -> dict:
    counts: dict = {}
    for reason in reasons:
        kind = classify_refusal(reason)
        counts[kind] = counts.get(kind, 0) + 1
    return dict(sorted(counts.items()))


# Requisito do contrato -> ações que podem produzir evidência para ele
_CRITERION_ACTIONS = {
    "same_resource": {"read_file"}, "stable_text": {"read_file"}, "eof": {"read_file"},
    "same_url": {"browser_read", "web_read"}, "observed_text": {"browser_read", "web_read"},
    "stable_source": {"create_workbook"}, "line_count": {"create_workbook"}, "word_count": {"create_workbook"},
    "reopened_cells": {"create_workbook"},
    "correct_format": {"create_document", "create_workbook", "create_source_report"},
    "content_verified": {"create_document", "create_workbook", "create_source_report"},
    "accessible_delivery": {"create_document", "create_workbook", "create_source_report"},
}
LEVELS = {0: "declarado", 1: "declarado", 2: "observado", 3: "verificado", 4: "objetivo comprovado"}


def requirement_matrix(goal, evidence) -> list[dict]:
    """Para cada requisito: nós que o atendem, maior nível de evidência e situação. Sem conteúdo de arquivo."""
    requirements = [(c, _CRITERION_ACTIONS.get(c, set())) for c in getattr(goal, "criteria", ()) or ()]
    if getattr(goal, "intent", "") == "deliver_artifact":
        from core.document_artifact import formats_of
        for fmt in formats_of(goal.expected) or [goal.expected]:
            requirements.append(("formato:" + str(fmt), {"create_workbook"} if fmt == "xlsx" else
                                 {"create_document", "create_source_report"}))
        if goal.destination:
            requirements.append(("destino", {"create_document", "create_workbook", "create_source_report"}))
    out = []
    for name, actions in requirements:
        rows = [r for r in evidence or () if r.get("action") in actions]
        if name.startswith("formato:"):
            fmt = name.split(":", 1)[1]
            rows = [r for r in rows if any(str(p).lower().endswith("." + fmt)
                                           for p in (r.get("artifacts") or {}).get("files", []))]
        if name == "destino":
            rows = [r for r in rows if (r.get("artifacts") or {}).get("exported")]
        ok = [r for r in rows if r.get("success") is True]
        level = max((int(r.get("evidence_level", 0) or 0) for r in ok), default=None)
        out.append({"requisito": name,
                    "nos": sorted({str(r.get("graph_node", r.get("step", "?"))) for r in rows}),
                    "evidencia": LEVELS.get(level, "sem evidência") if level is not None else "sem evidência",
                    "situacao": "atendido" if level is not None and level >= 3 else
                                "parcial" if ok else "sem evidência"})
    return out


def process_resources() -> dict:
    """CPU (ms de processo, todas as threads) e memória do PROCESSO inteiro; não isola uma execução concorrente."""
    import time
    out = {"cpu_ms": int(time.process_time() * 1000)}
    try:
        import psutil
        info = psutil.Process().memory_info()
        out["rss_mb"] = round(info.rss / 2**20, 1)
        peak = getattr(info, "peak_wset", None)
        if peak:
            out["pico_mb"] = round(peak / 2**20, 1)
    except Exception:
        pass
    return out


def summarize(run) -> dict:
    """Campos extras do histórico de uma execução: matriz de requisitos e recusas por categoria."""
    out = {}
    evidence = list(getattr(run, "evidence", None) or [])
    contract = getattr(run, "contract", None)
    if contract is not None and getattr(contract, "criteria", ()):
        out["requisitos"] = requirement_matrix(contract, evidence)
    refused = [r.get("error") or r.get("reason") or "" for r in evidence
               if r.get("status") in ("rejected", "needs_confirmation")]
    if refused:
        out["recusas"] = refusal_summary(refused)
    return out
