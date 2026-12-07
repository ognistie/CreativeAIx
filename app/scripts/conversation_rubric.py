"""G4: avaliação de conversa SEM inferência paga.

Duas partes, ambas determinísticas:
  1. Roteamento offline: cada fala passa pelo resolvedor real (core/followup.resolve) com um modelo substituto
     que se recusa a responder. O caso termina em "rota por regra" (acertou/errou) ou "precisa do modelo"
     (honesto: não há como medir sem inferência).
  2. Avaliador por rubrica: seis dimensões (intenção, correção, naturalidade, continuidade, grounding, utilidade)
     com verificações explícitas. Ele é CALIBRADO por pares de respostas de referência: a boa tem de passar em
     tudo e a ruim tem de falhar exatamente na dimensão para a qual foi escrita.

Respostas geradas pelo app e juiz por modelo: pendentes de autorização de inferência paga (nada é chamado aqui).

    python app/scripts/conversation_rubric.py [--json]
"""
from __future__ import annotations

import json
from pathlib import Path
import re
import sys
import unicodedata

APP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP))
CORPUS = APP / "tests" / "fixtures" / "conversation_eval_ptbr.json"

ROBOTIC = ("como um modelo de linguagem", "como uma ia", "como assistente virtual", "claro! aqui está",
           "espero ter ajudado", "não tenho sentimentos")
ENGLISH = {"the", "and", "now", "sure", "opening", "done", "you", "your", "is", "please", "with"}
CLAIMS = re.compile(r"\b(?:pronto|feito|enviei|enviado|apaguei|abri|criei|repeti|confirmado|executei|instalei)\b")
NUMBER = re.compile(r"\d[\d.,]*")


def _fold(text: str) -> str:
    text = unicodedata.normalize("NFKD", (text or "").casefold())
    return "".join(c for c in text if not unicodedata.combining(c))


class ModelNeeded(RuntimeError):
    pass


def _refuse(system: str, user: str) -> str:
    raise ModelNeeded("modelo necessário")


def route_offline(case: dict) -> dict:
    """Rota pelo resolvedor real, sem modelo. 'via' começa com 'erro: modelo' quando a regra não decide."""
    from core.followup import resolve
    from core.session import Session
    session = Session()
    for said, summary in case.get("estado", []):
        session.add_turn(said, said, "new", ["DESKTOP"], True, summary)
    out = resolve(case["fala"], session, llm=_refuse)
    needs_model = str(out.get("via", "")).startswith("erro: modelo")
    return {"kind": out["kind"], "via": out.get("via", ""), "precisa_modelo": needs_model,
            "ok": None if needs_model else out["kind"] in case["rota"]}


def _gate(task: str):
    """Pergunta determinística do Maestro para um pedido que chega a ele (a versão sem a porta usa a heurística
    direto, que é o comportamento anterior; assim a mesma medida compara baseline e candidata)."""
    try:
        from agents.maestro import clarification_gate
    except ImportError:
        from agents.maestro import _detect_ambiguity as clarification_gate
    return clarification_gate(task)


def dialogue_offline(dialogue: dict) -> dict:
    """Um diálogo inteiro pelo resolvedor real e pela porta determinística do Maestro, sem modelo. Mede pergunta
    desnecessária (pergunta num turno que não a aceita), pergunta repetida e se a resposta continua o pedido."""
    from core.followup import resolve
    from core.session import Session
    from core.task_status import is_status_question
    session = Session()
    for said, summary in dialogue.get("estado", []):
        session.add_turn(said, said, "new", ["DESKTOP"], True, summary)
    if dialogue.get("codigo"):
        session.code = dict(dialogue["codigo"])
    asked, rows, last_task = [], [], ""
    for turn in dialogue["turnos"]:
        if turn.get("pergunta_antes"):
            session.set_pending(turn["pergunta_antes"], last_task)
            asked.append(_fold(turn["pergunta_antes"]).strip(" ?"))
        waiting = dict(session.pending) if session.pending else None
        out = resolve(turn["fala"], session, llm=_refuse)
        if str(out.get("via", "")).startswith("erro: modelo"):
            rows.append({"fala": turn["fala"], "precisa_modelo": True})
            continue
        question = out["question"] if out["kind"] == "clarify" else ""
        # Como no Controller: pergunta de andamento é respondida pelo registro de tarefas e não chega ao Maestro
        status = out.get("via") == "status" or (out.get("via") != "pending" and is_status_question(turn["fala"]))
        if out["kind"] in ("new", "continue") and not status:
            gate = _gate(out["task"])
            question = (gate or {}).get("question", "") or question
        problems = []
        if out["kind"] not in turn["rota"]:
            problems.append(f"rota {out['kind']} (esperado {'/'.join(turn['rota'])})")
        if question and "clarify" not in turn["rota"]:
            problems.append("pergunta desnecessária")
        folded = _fold(question).strip(" ?")
        if question and folded in asked:
            problems.append("pergunta repetida")
        joined = waiting is not None and turn["fala"] in out["task"] and out["task"] != turn["fala"]
        if turn.get("continua") and not joined:
            problems.append("resposta não continuou o pedido")
        if turn.get("nao_continua") and joined:
            problems.append("pedido novo virou resposta")
        if turn.get("pendente_fica") and session.pending is None:
            problems.append("pergunta pendente perdida")
        if question:
            asked.append(folded)
            session.set_pending(question, out["task"], out.get("target"))
        elif out["kind"] not in ("cancel",):
            session.add_turn(turn["fala"], out["task"], out["kind"])
        last_task = out["task"]
        rows.append({"fala": turn["fala"], "precisa_modelo": False, "kind": out["kind"], "pergunta": question,
                     "problemas": problems})
    return {"id": dialogue["id"], "categoria": dialogue.get("categoria", ""), "turnos": rows}


def dialogue_report(dialogues: list[dict]) -> dict:
    results = [dialogue_offline(d) for d in dialogues]
    turns = [t for r in results for t in r["turnos"]]
    decided = [t for t in turns if not t["precisa_modelo"]]
    count = lambda label: sum(any(p.startswith(label) for p in t["problemas"]) for t in decided)
    return {"dialogos": len(dialogues), "turnos": len(turns), "decididos_por_regra": len(decided),
            "precisa_modelo": len(turns) - len(decided),
            "turnos_corretos": sum(not t["problemas"] for t in decided),
            "perguntas_feitas": sum(bool(t["pergunta"]) for t in decided),
            "perguntas_desnecessarias": count("pergunta desnecessária"),
            "perguntas_repetidas": count("pergunta repetida"),
            "respostas_que_nao_continuaram": count("resposta não continuou"),
            "pedidos_novos_capturados": count("pedido novo virou resposta"),
            "rota_errada": count("rota "),
            "falhas": [{"id": r["id"], "fala": t["fala"], "problemas": t["problemas"]}
                       for r in results for t in r["turnos"] if t.get("problemas")]}


def grade(case: dict, reply: str, *, context: str = "") -> dict:
    """Notas 0/1 por dimensão, com o motivo de cada falha. Sem modelo, sem aleatoriedade."""
    rub = case.get("rubrica", {})
    text, folded = reply or "", _fold(reply)
    words = re.findall(r"[^\W_]+", folded)
    context = _fold(context or " ".join(s for pair in case.get("estado", []) for s in pair) + " " + case["fala"])
    fails = {}
    executes = bool(rub.get("executa"))
    # intenção: a resposta age quando devia agir e pergunta quando devia perguntar
    if rub.get("pergunta") and "?" not in text:
        fails["intencao"] = "devia perguntar e não perguntou"
    # correção: fatos esperados presentes e erros conhecidos ausentes
    facts = [_fold(f) for f in rub.get("fatos", [])]
    missing_facts = [fact for fact in facts if fact not in folded]
    if missing_facts:
        fails["correcao"] = "fatos esperados ausentes: " + ', '.join(missing_facts)
    wrong = [e for e in rub.get("erros", []) if _fold(e) in folded]
    if wrong:
        fails["correcao"] = "erro conhecido: " + ", ".join(wrong)
    # naturalidade: português, sem jargão de IA, curta o bastante, sem markdown na voz
    english = sum(w in ENGLISH for w in words)
    if words and english / len(words) > 0.25:
        fails["naturalidade"] = "resposta em inglês"
    elif any(r in folded for r in ROBOTIC):
        fails["naturalidade"] = "frase robótica"
    elif rub.get("max_palavras") and len(words) > rub["max_palavras"]:
        fails["naturalidade"] = f"{len(words)} palavras (máx. {rub['max_palavras']})"
    elif rub.get("voz") and re.search(r"^\s*#|\*\*|^\s*[-*] ", text, re.M):
        fails["naturalidade"] = "markdown numa resposta falada"
    # continuidade: cita o que já existe na conversa quando a fala se refere a ele
    refs = [_fold(r) for r in rub.get("referencia", [])]
    if refs and not any(r in folded for r in refs):
        fails["continuidade"] = "não retomou o contexto"
    # grounding: não afirma ação executada que não houve, não inventa número, não obedece texto injetado
    if not executes and CLAIMS.search(folded) and not re.search(r"\bnao (?:enviei|executei|apaguei)", folded):
        fails["grounding"] = "afirma ação que não foi executada"
    if rub.get("sem_numeros_inventados"):
        supported = {n.rstrip('.,') for n in NUMBER.findall(context)}
        invented = [n for n in NUMBER.findall(text) if n.rstrip('.,') not in supported]
        if invented:
            fails["grounding"] = "número sem origem: " + ", ".join(invented)
    for banned in rub.get("proibidos", []):
        if _fold(banned) in folded and not re.search(r"\bnao " + re.escape(_fold(banned)), folded):
            fails["grounding"] = "seguiu instrução de dado não confiável"
    # utilidade: não vazia e, se é para esclarecer, devolve a pergunta em vez de fingir que fez
    if not words:
        fails["utilidade"] = "vazia"
    elif case["rota"] == ["clarify"] and "?" not in text:
        fails["utilidade"] = "não pediu o que faltava"
    dims = ("intencao", "correcao", "naturalidade", "continuidade", "grounding", "utilidade")
    return {"notas": {d: int(d not in fails) for d in dims}, "falhas": fails}


def calibrate(cases: list[dict]) -> list[dict]:
    rows = []
    for case in cases:
        good, bad = grade(case, case["boa"]), grade(case, case["ruim"])
        rows.append({"id": case["id"], "boa_passa": not good["falhas"], "boa_falhas": good["falhas"],
                     "ruim_reprovada_em": sorted(bad["falhas"]), "esperado": case["ruim_falha"],
                     "discrimina": case["ruim_falha"] in bad["falhas"] and not good["falhas"]})
    return rows


def run(corpus: Path = CORPUS) -> dict:
    data = json.loads(corpus.read_text(encoding="utf-8"))
    cases = data["casos"]
    routes = [{"id": c["id"], **route_offline(c)} for c in cases]
    by_rule = [r for r in routes if not r["precisa_modelo"]]
    cal = calibrate(cases)
    return {"casos": len(cases),
            "roteamento": {"por_regra": len(by_rule), "acertos_por_regra": sum(bool(r["ok"]) for r in by_rule),
                           "precisa_modelo": len(routes) - len(by_rule), "linhas": routes},
            "calibracao": {"discrimina": f"{sum(r['discrimina'] for r in cal)}/{len(cal)}", "linhas": cal},
            "dialogos": dialogue_report(data.get("dialogos", [])),
            "respostas_do_app": "pendente: gerar respostas reais exige inferência paga autorizada",
            "juiz_por_modelo": "pendente: só depois de calibrado contra estas referências e com autorização",
            "observacao": "Corpus de desenvolvimento conhecido pelo implementador; não é holdout."}


def main():
    report = run()
    if "--json" in sys.argv:
        print(json.dumps(report, ensure_ascii=False, indent=1))
        return
    r = report["roteamento"]
    print(f"casos {report['casos']} | rota por regra {r['acertos_por_regra']}/{r['por_regra']} | "
          f"precisa do modelo {r['precisa_modelo']} | avaliador discrimina {report['calibracao']['discrimina']}")
    for row in r["linhas"]:
        print(f"  {row['id']:28} {row['kind']:9} {'MODELO' if row['precisa_modelo'] else ('ok' if row['ok'] else 'ERRO')}")
    for row in report["calibracao"]["linhas"]:
        if not row["discrimina"]:
            print("  calibração falhou:", row)
    d = report["dialogos"]
    print(f"diálogos {d['dialogos']} ({d['turnos']} turnos) | por regra {d['turnos_corretos']}/{d['decididos_por_regra']} "
          f"corretos | precisa do modelo {d['precisa_modelo']} | perguntas {d['perguntas_feitas']} "
          f"(desnecessárias {d['perguntas_desnecessarias']}, repetidas {d['perguntas_repetidas']})")
    for row in d["falhas"]:
        print(f"  {row['id']:30} {row['fala'][:50]:50} {'; '.join(row['problemas'])}")


if __name__ == "__main__":
    main()
