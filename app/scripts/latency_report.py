"""
Relatorio de latencia a partir do historico real (desktop/data/history.jsonl).

Mostra, por tipo de pedido, a mediana (p50) e o p95 do tempo total, as chamadas de
IA e, nas execucoes com `timing` (a partir da rodada 5), onde o tempo foi:
resolver, Maestro, plano do agente, passos no PC e tempo esperando o modelo.

Uso:
    python scripts/latency_report.py                 # tudo
    python scripts/latency_report.py --since 2026-10-09
    python scripts/latency_report.py --last 50
    python scripts/latency_report.py --voice         # conversa: do fim da fala ate cada etapa
    python scripts/latency_report.py --history corpus.jsonl   # outro arquivo (ex.: corpus sintetico)
"""
from __future__ import annotations

import argparse
import json
import re
import statistics
from collections import defaultdict
from pathlib import Path

HISTORY = Path(__file__).resolve().parent.parent / "desktop" / "data" / "history.jsonl"
VOICE = Path(__file__).resolve().parent.parent / "memory" / "voice_latency.jsonl"
VOICE_STAGES = (("first_delta_s", "transcricao chega"), ("agent_voice_s", "agente comeca a falar"),
                ("flush_s", "fala dada por encerrada"), ("understood_s", "app entende o pedido"),
                ("dispatched_s", "pedido enviado"), ("started_s", "execucao comeca"), ("finished_s", "tarefa termina"))


def voice_report(rows: list) -> str:
    """Mediana (p50) e p95 de cada etapa, em segundos desde o fim da fala."""
    lines = [f"{len(rows)} falas ({sum(1 for r in rows if r.get('kind') == 'command')} pedidos)"]
    for key, label in VOICE_STAGES:
        values = [r[key] for r in rows if isinstance(r.get(key), (int, float))]
        if values:
            lines.append(f"  {label:<26} mediana {statistics.median(values):5.2f} s   p95 {pct(values, .95):5.2f} s   n={len(values)}")
    return "\n".join(lines)

KINDS = [
    ("abrir app/site", re.compile(r"^(?:abr[aei]r?|abrir|abre|entr[ae]|acess[ae])\b(?!.*\b(?:e|pesquis|cri|escrev|faz|fa[çc]a)\b)", re.I)),
    ("pesquisar", re.compile(r"\b(?:pesquis|procur|busc)", re.I)),
    ("planilha/dados", re.compile(r"\b(?:planilha|excel|gr[aá]fico|tabela)\b", re.I)),
    ("site/codigo", re.compile(r"\b(?:site|script|c[oó]digo|programa|landing|p[aá]gina web)\b", re.I)),
    ("escrever/ditar", re.compile(r"\b(?:escrev|anot|digit)", re.I)),
]


def kind_of(task: str) -> str:
    for name, rx in KINDS:
        if rx.search(task or ""):
            return name
    return "outros"


def pct(values: list[float], q: float) -> float:
    v = sorted(values)
    return v[min(len(v) - 1, int(round(q * (len(v) - 1))))] if v else 0.0


def report(rows: list, since: str = "", last: int = 0) -> str:
    """Tempo por tipo de pedido, por fase, por modelo e por ferramenta; sem I/O."""
    rows = [r for r in rows if not r.get("dry_run") and r.get("started_at", "") >= since]
    if last:
        rows = rows[-last:]
    if not rows:
        return "Sem execucoes no periodo."
    out = [f"{len(rows)} execucoes  ({rows[0]['started_at'][:10]} a {rows[-1]['started_at'][:10]})", "",
           f"{'tipo':16} {'n':>4} {'mediana':>8} {'p95':>7} {'IA/tarefa':>9} {'sucesso':>8}"]
    groups = defaultdict(list)
    for r in rows:
        groups[kind_of(r.get("task", ""))].append(r)
    for name in [k for k, _ in KINDS] + ["outros"]:
        g = groups.get(name)
        if not g:
            continue
        secs = [r["duration_ms"] / 1000 for r in g]
        calls = [r.get("metrics", {}).get("api_calls", 0) for r in g]
        ok = sum(bool(r.get("success")) for r in g) / len(g)
        out.append(f"{name:16} {len(g):>4} {statistics.median(secs):7.1f}s {pct(secs, .95):6.1f}s "
                   f"{statistics.mean(calls):9.1f} {ok:8.0%}")

    timed = [r for r in rows if r.get("timing")]
    if timed:
        out += ["", f"Onde o tempo foi ({len(timed)} execucoes com medicao por fase, mediana em s):"]
        phases = ["resolve", "maestro", "agent_plan", "steps"]
        out.append(f"{'tipo':16} " + " ".join(f"{p:>10}" for p in phases) + f" {'esperando IA':>13}")
        tg = defaultdict(list)
        for r in timed:
            tg[kind_of(r.get("task", ""))].append(r)
        for name, g in tg.items():
            cols = [statistics.median(r["timing"].get(p, 0) / 1000 for r in g) for p in phases]
            llm = statistics.median(r.get("metrics", {}).get("llm_ms", 0) / 1000 for r in g)
            out.append(f"{name:16} " + " ".join(f"{c:10.1f}" for c in cols) + f" {llm:13.1f}")

    def table(title, field, key):
        per = defaultdict(lambda: {"calls": 0, "ms": [], "extra": 0.0})
        for r in rows:
            source = r.get(field) if field == "tools" else r.get("metrics", {}).get(field)
            for name, row in (source or {}).items():
                per[name]["calls"] += row.get("calls", 0)
                per[name]["ms"].append(row.get("ms", 0) / max(1, row.get("calls", 0)))
                per[name]["extra"] += row.get(key, 0)
        if not per:
            return []
        label = "custo US$" if key == "cost_usd" else "falhas"
        lines = ["", title, f"{'nome':24} {'chamadas':>8} {'p50 ms':>8} {'p95 ms':>8} {label:>10}"]
        for name, row in sorted(per.items(), key=lambda item: -item[1]["calls"]):
            extra = f"{row['extra']:10.4f}" if key == "cost_usd" else f"{int(row['extra']):10d}"
            lines.append(f"{name[:24]:24} {row['calls']:>8} {statistics.median(row['ms']):8.0f} "
                         f"{pct(row['ms'], .95):8.0f} {extra}")
        return lines

    out += table("Por modelo (ms por chamada em cada execucao):", "by_model", "cost_usd")
    out += table("Por ferramenta (ms por chamada em cada execucao):", "tools", "failures")
    return "\n".join(out)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--since", default="", help="AAAA-MM-DD")
    ap.add_argument("--last", type=int, default=0)
    ap.add_argument("--voice", action="store_true", help="tempos da conversa de voz")
    ap.add_argument("--history", type=Path, default=HISTORY, help="arquivo JSONL de execucoes")
    args = ap.parse_args()

    if args.voice:
        lines = VOICE.read_text(encoding="utf-8").splitlines() if VOICE.exists() else []
        voice = [r for r in map(json.loads, lines) if r.get("at", "") >= args.since]
        print(voice_report(voice[-args.last:] if args.last else voice))
        return
    rows = [json.loads(l) for l in args.history.read_text(encoding="utf-8").splitlines() if l.strip()]
    print(report(rows, args.since, args.last))


if __name__ == "__main__":
    main()
