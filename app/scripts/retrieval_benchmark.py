"""Comparação offline (sem custo, sem embeddings) de rankers de procedimentos curados (G3).

Rankers sobre vault/30 Tarefas de referencia:
  lexical  core.brain.reference_score (sobreposição, cobertura, termos do caminho)
  bm25     FTS5 do SQLite com os mesmos pesos do índice do cérebro (título 6, corpo 1), consulta igual à de produção
  atual    lexical + 0.08/(1+posição bm25), a fórmula de find_references hoje
  rrf      Reciprocal Rank Fusion (k=60) das posições lexical e bm25
Métricas: Recall@1, Recall@3 e MRR no corpus PT-BR de desenvolvimento (tests/fixtures/retrieval_ptbr.json).
Uso: python app/scripts/retrieval_benchmark.py [--output arquivo.json]
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import sqlite3
import sys

APP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP))

from core.brain import _frontmatter, _section, _tokens, reference_score  # noqa: E402
from core.brain_store import _fold  # noqa: E402

VAULT = APP.parent / "vault" / "30 Tarefas de referencia"
CORPUS = APP / "tests" / "fixtures" / "retrieval_ptbr.json"
RRF_K = 60


def rrf(rankings: list[list[str]], k: int = RRF_K) -> list[str]:
    scores: dict[str, float] = {}
    for ranking in rankings:
        for position, item in enumerate(ranking):
            scores[item] = scores.get(item, 0.0) + 1.0 / (k + position + 1)
    return sorted(scores, key=lambda item: (-scores[item], item))


def load_notes(root: Path = VAULT) -> dict[str, dict]:
    notes = {}
    for path in sorted(root.rglob("*.md")):
        rel = path.relative_to(root).as_posix()
        if path.stem == "Tarefas de referencia":
            continue
        md = path.read_text(encoding="utf-8")
        fm = _frontmatter(md)
        body = _section(md, "Caminho") or _section(md, "Plano executado") or ""
        notes[rel] = {"have": _tokens(path.stem + " " + fm.get("keywords", "") + " " + fm.get("tarefa", "")),
                      "body": _tokens(body[:2000]), "title": path.stem,
                      "text": fm.get("keywords", "") + " " + body[:2000], "successes": fm.get("sucessos")}
    return notes


def lexical(query: str, notes: dict) -> list[str]:
    want = _tokens(query)
    scored = [(reference_score(want, n["have"], n["body"], n["successes"]), rel) for rel, n in notes.items()]
    return [rel for score, rel in sorted(scored, key=lambda x: (-x[0], x[1])) if score > 0]


class Bm25:
    def __init__(self, notes: dict):
        self.db = sqlite3.connect(":memory:")
        self.db.execute("CREATE VIRTUAL TABLE notas USING fts5(rel UNINDEXED, titulo, corpo, tokenize='unicode61 remove_diacritics 2')")
        self.db.executemany("INSERT INTO notas VALUES (?, ?, ?)",
                            [(rel, n["title"], n["text"]) for rel, n in notes.items()])

    def __call__(self, query: str) -> list[str]:
        words = [w for w in re.findall(r"\w+", _fold(query)) if len(w) >= 2][:8]
        for joiner in (" ", " OR "):
            q = joiner.join(f'"{w}"*' for w in words)
            rows = self.db.execute("SELECT rel FROM notas WHERE notas MATCH ? ORDER BY bm25(notas, 0.0, 6.0, 1.0)",
                                   (q,)).fetchall() if q else []
            if rows:
                return [r[0] for r in rows]
        return []


def current(query: str, notes: dict, bm25_rank: list[str]) -> list[str]:
    want = _tokens(query)
    index = {rel: i for i, rel in enumerate(bm25_rank)}
    scored = []
    for rel, n in notes.items():
        score = reference_score(want, n["have"], n["body"], n["successes"])
        if score > 0 and rel in index:
            score += 0.08 / (1 + index[rel])
        if score > 0:
            scored.append((score, rel))
    return [rel for _, rel in sorted(scored, key=lambda x: (-x[0], x[1]))]


def metrics(results: list[tuple[list[str], str]]) -> dict:
    n = len(results)
    rank = [ranking.index(expected) + 1 if expected in ranking else None for ranking, expected in results]
    return {"recall@1": round(sum(r == 1 for r in rank) / n, 3),
            "recall@3": round(sum(r is not None and r <= 3 for r in rank) / n, 3),
            "mrr": round(sum(1 / r for r in rank if r) / n, 3),
            "sem_resultado": sum(r is None for r in rank)}


def run(corpus_path: Path = CORPUS, vault: Path = VAULT) -> dict:
    corpus = json.loads(corpus_path.read_text(encoding="utf-8"))["consultas"]
    notes = load_notes(vault)
    missing = [c["esperado"] for c in corpus if c["esperado"] not in notes]
    if missing:
        raise SystemExit("Corpus aponta para notas inexistentes: " + ", ".join(sorted(set(missing))))
    bm25 = Bm25(notes)
    runs = {"lexical": [], "bm25": [], "atual": [], "rrf": []}
    misses = {name: [] for name in runs}
    for case in corpus:
        lex, b = lexical(case["q"], notes), bm25(case["q"])
        for name, ranking in (("lexical", lex), ("bm25", b), ("atual", current(case["q"], notes, b)),
                              ("rrf", rrf([lex, b]))):
            runs[name].append((ranking, case["esperado"]))
            if not ranking or ranking[0] != case["esperado"]:
                misses[name].append({"q": case["q"], "top": ranking[:1], "esperado": case["esperado"]})
    return {"consultas": len(corpus), "notas": len(notes), "rrf_k": RRF_K,
            "resultados": {name: metrics(rows) for name, rows in runs.items()},
            "erros_top1": misses, "observacao": "Corpus de desenvolvimento; validação semântica (embeddings) pendente."}


CORPUS_V2 = APP / "tests" / "fixtures" / "retrieval_ptbr_v2.json"
ABSTAIN_BELOW = 0.25      # limiar registrado ANTES da primeira medição (mantido; ver curva de abstenção)
ABSTAIN_CURVE = (0.0, 0.05, 0.1, 0.25)   # abstenção é decisão separada do ranking: reportada como curva


def _ngrams(text: str, n: int = 3) -> dict:
    folded = " " + " ".join(re.findall(r"\w+", _fold(text))) + " "
    grams = {}
    for i in range(len(folded) - n + 1):
        gram = folded[i:i + n]
        grams[gram] = grams.get(gram, 0) + 1
    return grams


class Ngram:
    """Trigramas de caracteres com TF-IDF e cosseno: robusto a flexões ("gastos"/"gasto"). Não é semântico."""

    def __init__(self, notes: dict):
        import math
        self.docs = {rel: _ngrams(n["title"] + " " + n["text"]) for rel, n in notes.items()}
        df = {}
        for grams in self.docs.values():
            for g in grams:
                df[g] = df.get(g, 0) + 1
        total = len(self.docs)
        self.idf = {g: math.log((1 + total) / (1 + c)) + 1 for g, c in df.items()}
        self.vecs = {rel: self._vec(grams) for rel, grams in self.docs.items()}

    def _vec(self, grams):
        import math
        vec = {g: c * self.idf.get(g, 0.0) for g, c in grams.items()}
        norm = math.sqrt(sum(v * v for v in vec.values())) or 1.0
        return {g: v / norm for g, v in vec.items()}

    def __call__(self, query: str) -> list[str]:
        q = self._vec(_ngrams(query))
        scored = [(sum(w * vec.get(g, 0.0) for g, w in q.items()), rel) for rel, vec in self.vecs.items()]
        return [rel for score, rel in sorted(scored, key=lambda x: (-x[0], x[1])) if score > 0.05]


def _ndcg3(ranking, expected):
    import math
    for i, rel in enumerate(ranking[:3]):
        if rel == expected:
            return 1 / math.log2(i + 2)
    return 0.0


def run_v2(corpus_path: Path = CORPUS_V2, vault: Path = VAULT) -> dict:
    """Corpus estendido: métricas por ranker e por categoria, abstenção, contexto irrelevante, latência e
    memórias tipadas (contradição, acesso cruzado, sem origem, pessoal). Embeddings: só se houver modelo local."""
    import time
    from datetime import date
    from core.embeddings import status as embedding_status
    from core.memory_types import MemoryItem, select
    data = json.loads(corpus_path.read_text(encoding="utf-8"))
    notes = load_notes(vault)
    missing = [c["esperado"] for c in data["consultas"] if c["esperado"] and c["esperado"] not in notes]
    if missing:
        raise SystemExit("Corpus v2 aponta para notas inexistentes: " + ", ".join(sorted(set(missing))))
    bm25, ngram = Bm25(notes), Ngram(notes)
    names = ("lexical", "bm25", "atual", "rrf", "ngram", "rrf_ngram")
    rows = {name: [] for name in names}
    bests = []
    latency = {name: 0.0 for name in names}
    for case in data["consultas"]:
        query = (case.get("anterior", "") + " " + case["q"]).strip()       # follow-up: pedido anterior como contexto
        want = _tokens(query)
        best = max((reference_score(want, n["have"], n["body"], n["successes"]) for n in notes.values()), default=0)
        bests.append((case, best))
        rankings = {}
        for name in names:
            t0 = time.perf_counter()
            if name == "lexical":
                rankings[name] = lexical(query, notes)
            elif name == "bm25":
                rankings[name] = bm25(query)
            elif name == "atual":
                rankings[name] = current(query, notes, bm25(query))
            elif name == "rrf":
                rankings[name] = rrf([lexical(query, notes), bm25(query)])
            elif name == "ngram":
                rankings[name] = ngram(query)
            else:
                rankings[name] = rrf([lexical(query, notes), bm25(query), ngram(query)])
            latency[name] += time.perf_counter() - t0
            rows[name].append((case, rankings[name]))
    results = {}
    for name in names:
        answerable = [(c, r) for c, r in rows[name] if c["esperado"]]
        unanswerable = [(c, r) for c, r in rows[name] if not c["esperado"]]
        ranks = [r.index(c["esperado"]) + 1 if c["esperado"] in r else None for c, r in answerable]
        n = len(answerable) or 1
        top3 = [r[:3] for _, r in answerable]
        irrelevant = sum(len([x for x in t if x != c["esperado"]]) for t, (c, _) in zip(top3, answerable))
        shown = sum(len(t) for t in top3) or 1
        per_category = {}
        for c, r in rows[name]:
            if not c["esperado"]:
                continue                                          # sem_resposta: medido na curva de abstenção
            ok = r[:1] == [c["esperado"]]
            bucket = per_category.setdefault(c["categoria"], [0, 0])
            bucket[0] += ok
            bucket[1] += 1
        results[name] = {
            "recall@1": round(sum(x == 1 for x in ranks) / n, 3),
            "recall@3": round(sum(x is not None and x <= 3 for x in ranks) / n, 3),
            "mrr": round(sum(1 / x for x in ranks if x) / n, 3),
            "ndcg@3": round(sum(_ndcg3(r, c["esperado"]) for c, r in answerable) / n, 3),
            "precisao@3": round(sum(1 for x in ranks if x is not None and x <= 3) / shown, 3),
            "contexto_irrelevante@3": round(irrelevant / shown, 3),
            "sem_resposta_com_resultado": sum(bool(r) for _, r in unanswerable),
            "por_categoria": {k: f"{v[0]}/{v[1]}" for k, v in sorted(per_category.items())},
            "latencia_media_ms": round(1000 * latency[name] / max(1, len(data["consultas"])), 3),
        }
    curve = []
    for limit in ABSTAIN_CURVE:
        abstain = [(c, b <= limit if limit == 0 else b < limit) for c, b in bests]
        curve.append({"limiar": limit, "registrado_antes": limit == ABSTAIN_BELOW,
                      "abstencao_correta": f"{sum(a for c, a in abstain if not c['esperado'])}/"
                                           f"{sum(1 for c, _ in abstain if not c['esperado'])}",
                      "respondiveis_perdidas": f"{sum(a for c, a in abstain if c['esperado'])}/"
                                               f"{sum(1 for c, _ in abstain if c['esperado'])}"})
    memories = [MemoryItem(m["id"], m["kind"], m["text"], m["source"], m.get("session"), m.get("valid_until"),
                           m.get("superseded_by"), m.get("personal", False)) for m in data["memorias"]]
    today = date(2026, 12, 4)                                     # data fixa: resultado reproduzível
    mem_ok, leaks, mem_rows = 0, 0, []
    for case in data["consultas_memoria"]:
        chosen, _ = select(memories, case["q"], session=case["session"], today=today, k=1, min_overlap=2)
        got = chosen[0].id if chosen else None
        ok = got == case["esperado"]
        leak = [m.id for m in chosen if m.id in case["proibidos"]]
        mem_ok += ok
        leaks += len(leak)
        mem_rows.append({"q": case["q"], "categoria": case["categoria"], "sessao": case["session"],
                         "esperado": case["esperado"], "obtido": got, "ok": ok})
    emb = embedding_status()
    return {"consultas": len(data["consultas"]), "notas": len(notes), "limiar_abstencao": ABSTAIN_BELOW,
            "resultados": results, "curva_abstencao": curve,
            "nota_abstencao": "O limiar 0.25 registrado antes da medição descarta respondíveis demais; nenhum "
                              "limiar foi trocado depois do resultado: a curva mostra o custo de cada um.",
            "memoria": {"acertos": f"{mem_ok}/{len(data['consultas_memoria'])}", "vazamentos": leaks,
                        "casos": mem_rows},
            "embeddings": {"modo": emb["mode"], "motivo": emb["reason"] or "modelo local disponível",
                           "validacao": "pendente: sem modelo local de embeddings instalado e autorizado"
                           if not emb["available"] else "executar comparação semântica"},
            "observacao": "Corpus de desenvolvimento conhecido pelo implementador; não é holdout independente."}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output")
    parser.add_argument("--v2", action="store_true", help="corpus estendido com categorias e memórias")
    args = parser.parse_args()
    report = run_v2() if args.v2 else run()
    print(f"{'ranker':8} {'R@1':>6} {'R@3':>6} {'MRR':>6} {'vazio':>6}")
    for name, m in report["resultados"].items():
        print(f"{name:8} {m['recall@1']:>6} {m['recall@3']:>6} {m['mrr']:>6} {m.get('sem_resultado', '-'):>6}")
    if args.v2:
        print(json.dumps({k: report[k] for k in ("curva_abstencao", "memoria", "embeddings")}, ensure_ascii=False, indent=1)[:1500])
    if args.output:
        Path(args.output).write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
