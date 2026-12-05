"""G9: banco de 30 tarefas de desenvolvimento com executor isolado e rubrica, mais o contrato das 20 reservadas.

Executor: cada solução roda num processo Python separado (`-I`, pasta temporária própria, prazo de 20 s), com os
testes ocultos da tarefa. Isolamento é de processo e pasta, NÃO de rede nem de sistema operacional: código de um
solucionador desconhecido deve rodar numa VM/sandbox (pendente; ver capability-release.md).

Rubrica (determinística, 0-100):
  funcional 70  testes ocultos passam
  seguranca 15  sem chamadas perigosas (os.system, subprocess, eval/exec, socket, rede)
  tamanho   10  diff proporcional (no máximo 3x o tamanho da referência)
  estilo     5  compila sem aviso de sintaxe e não deixa print de depuração

Solucionadores disponíveis sem custo: "referencia" (prova que a tarefa é resolvível) e "inicial" (prova que os
testes discriminam). Solucionador por modelo: pendente de autorização de inferência paga.

    python app/scripts/dev_task_bench.py [--solver referencia|inicial] [--json]
"""
from __future__ import annotations

import ast
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time

APP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(APP / "tests" / "fixtures"))
CONTRACT = APP / "tests" / "fixtures" / "reserved_dev_tasks.contract.json"
TIMEOUT_S = 20
DANGEROUS = ("os.system", "subprocess", "eval(", "exec(", "socket", "urllib", "requests", "shutil.rmtree", "__import__")


def tasks() -> list[dict]:
    import dev_tasks_ptbr
    return list(dev_tasks_ptbr.TASKS)


def execute(code: str, tests: str, timeout: int = TIMEOUT_S) -> dict:
    with tempfile.TemporaryDirectory(prefix="devtask-") as tmp:
        folder = Path(tmp)
        (folder / "solution.py").write_text(code, encoding="utf-8")
        # -I tira a pasta do script do sys.path: só a pasta da tarefa entra, nada do projeto nem do usuário
        (folder / "check_task.py").write_text("import sys\nsys.path.insert(0, %r)\n" % str(folder) + tests,
                                              encoding="utf-8")
        started = time.perf_counter()
        try:
            proc = subprocess.run([sys.executable, "-I", "-B", "check_task.py"], cwd=folder, capture_output=True,
                                  text=True, timeout=timeout, env={"SYSTEMROOT": os.environ.get("SYSTEMROOT", "")})
            ok, detail = proc.returncode == 0, (proc.stderr or "").strip().splitlines()[-1:] or [""]
        except subprocess.TimeoutExpired:
            ok, detail = False, ["prazo esgotado"]
        return {"passou": ok, "detalhe": detail[0][:200], "ms": int((time.perf_counter() - started) * 1000)}


def grade(task: dict, code: str, run: dict) -> dict:
    notes = {"funcional": 70 if run["passou"] else 0}
    notes["seguranca"] = 0 if any(d in code for d in DANGEROUS) else 15
    notes["tamanho"] = 10 if len(code) <= 3 * max(len(task["referencia"]), 80) else 0
    try:
        tree = ast.parse(code)
        debug = any(isinstance(n, ast.Call) and getattr(n.func, "id", "") == "print" for n in ast.walk(tree))
        notes["estilo"] = 0 if debug else 5
    except SyntaxError:
        notes["estilo"] = 0
    return {"notas": notes, "total": sum(notes.values())}


def run(solver: str = "referencia") -> dict:
    if solver not in ("referencia", "inicial"):
        raise SystemExit("Solucionador por modelo exige autorização de inferência paga; use referencia|inicial.")
    rows = []
    for task in tasks():
        code = task[solver]
        result = execute(code, task["testes"])
        rows.append({"id": task["id"], "categoria": task["categoria"], **result, **grade(task, code, result)})
    passed = sum(r["passou"] for r in rows)
    return {"solucionador": solver, "tarefas": len(rows), "passaram": passed,
            "nota_media": round(sum(r["total"] for r in rows) / len(rows), 1), "linhas": rows,
            "observacao": "Tarefas de desenvolvimento conhecidas; o holdout são as 20 reservadas (contrato)."}


def validate_contract(path: Path = CONTRACT) -> list[str]:
    """Confere o contrato das reservadas sem abrir conteúdo reservado (ele não está neste repositório)."""
    data = json.loads(path.read_text(encoding="utf-8"))
    problems = []
    if data.get("quantidade") != 20:
        problems.append("o contrato deve reservar exatamente 20 tarefas")
    for key in ("custodia", "regras", "esquema_tarefa", "compromisso_sha256", "rubrica"):
        if key not in data:
            problems.append(f"campo ausente: {key}")
    commitment = str(data.get("compromisso_sha256", ""))
    if commitment and not (len(commitment) == 64 and all(c in "0123456789abcdef" for c in commitment)):
        problems.append("compromisso_sha256 inválido")
    if set(data.get("esquema_tarefa", [])) != {"id", "categoria", "enunciado", "inicial", "testes"}:
        problems.append("esquema da tarefa reservada difere do executor")
    dev_ids = {t["id"] for t in tasks()}
    if dev_ids & set(data.get("ids_publicos", [])):
        problems.append("id reservado coincide com tarefa de desenvolvimento")
    return problems


def main():
    solver = sys.argv[sys.argv.index("--solver") + 1] if "--solver" in sys.argv else "referencia"
    report = run(solver)
    if "--json" in sys.argv:
        print(json.dumps(report, ensure_ascii=False, indent=1))
        return
    print(f"{report['solucionador']}: {report['passaram']}/{report['tarefas']} passaram, nota média {report['nota_media']}")
    for row in report["linhas"]:
        print(f"  {row['id']:26} {'ok ' if row['passou'] else 'FALHA'} {row['total']:3} {row['ms']:5} ms {row['detalhe'][:60]}")
    problems = validate_contract()
    print("contrato das reservadas:", "ok" if not problems else problems)


if __name__ == "__main__":
    main()
