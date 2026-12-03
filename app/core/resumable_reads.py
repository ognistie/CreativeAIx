"""Lote de leituras locais, com retomada explícita no mesmo escopo de conversa."""
import re
import stat
from pathlib import Path
import os
from uuid import uuid4

from core.action_policy import authorize
from core.automation_files import FileActions
from core.composed_runtime import PendingOrder, Stage, execute_graph, open_graph
from core.paths import is_network_path
from core.task_ledger import LedgerUnavailable
from core.verification import bounded_content, file_identity


_TEXT = r'(?i:leia)(?: (?i:integralmente))? ("[^"\r\n]+"(?: (?i:e) "[^"\r\n]+"){0,4})( (?i:com retomada))?\.?'
_TOKEN = r'read-[a-f0-9]{32}'


def parse(message):
    token, body = None, message.strip()
    if body.startswith("/retomar-leitura"):
        match = re.fullmatch(r'/retomar-leitura (' + _TOKEN + r') (.+)', body)
        if not match:
            raise ValueError('Informe /retomar-leitura, o identificador e o pedido original.')
        token, body = match.groups()
    match = re.fullmatch(_TEXT, body)
    if not match:
        if token:
            raise ValueError("O pedido original de leitura é obrigatório.")
        return None
    paths = tuple(re.findall(r'"([^"]+)"', match[1]))
    if not match[2]:
        # O caminho convencional continua atendendo os formatos e tamanhos fora deste contrato.
        if len(paths) < 2 or any(not Path(value).is_absolute() or Path(value).suffix.lower() != ".txt"
                                 or is_network_path(value) for value in paths):
            if token:
                raise ValueError("Pedido fora do contrato de retomada.")
            return None
        for value in paths:
            try:
                if Path(value).stat().st_size > 4999:
                    if token:
                        raise ValueError("Arquivo fora do limite de retomada.")
                    return None
            except FileNotFoundError:
                pass
            except OSError:
                if token:
                    raise ValueError("Arquivo indisponível para retomada.") from None
                return None
    return body, paths, token


def plan(paths):
    return {"analysis": "Ler integralmente os arquivos indicados, com checkpoint.",
            "fast_path": "leitura_retomavel",
            "subtasks": [{"agent": "FILE", "task": f"Ler arquivo {index}"} for index in range(1, len(paths) + 1)]}


def _plain_source(path):
    """Confere cada ancestral sem seguir reparse points ou links."""
    for node in (*reversed(path.parents), path):
        try:
            info = node.lstat()
        except FileNotFoundError:
            return node == path
        if stat.S_ISLNK(info.st_mode) or getattr(info, "st_file_attributes", 0) & 0x400:
            return False
    return True


def execute(run, ledger, request, *, session, notify=lambda _: None, per_agent=None):
    original, sources, resume = request
    if not session or parse(run.contract.original) != request:
        raise LedgerUnavailable("Pedido ou sessão incompatível com o checkpoint.")
    if len({os.path.normcase(os.path.normpath(source)) for source in sources}) != len(sources):
        raise ValueError("Informe arquivos distintos.")
    for source in sources:
        path = Path(source)
        if (is_network_path(source) or not path.is_absolute() or path.suffix.lower() != ".txt"
                or ".." in path.parts or ":" in source[len(path.drive):] or not _plain_source(path)):
            raise ValueError("Use arquivos TXT locais por caminho absoluto, sem redirecionamento.")

    from core.run_context import RunContext
    graph = RunContext(original, run.cancelled, run.deadline, run.budget, max_actions=run.max_actions,
                       dry_run=run.dry_run, file_roots=tuple(sorted({str(Path(p).parent) for p in sources})))

    def make_stage(source):
        params = {"path": source}
        parent = Path(source).parent

        def stamp():
            if (not _plain_source(Path(source))
                    or authorize("FILE", original, "read_file", params, file_scope=[parent])):
                raise PermissionError("Leitura fora do escopo aprovado.")
            identity = file_identity(source)
            if identity is None or not stat.S_ISREG(identity[3]) or identity[4] > 20000:
                raise LedgerUnavailable("O arquivo não é regular ou excede o limite da leitura retomável.")
            digest = bounded_content(source)
            if digest is None or file_identity(source) != identity:
                raise LedgerUnavailable("A origem mudou durante a conferência.")
            return [list(identity), digest]

        def read(_inputs):
            before = stamp()
            row = graph.execute_step("FILE", "read_file", params, FileActions()._read_file,
                                   adaptive=False, authorize_patch=lambda _: False, allow_directory=lambda _: False)
            if (row.get("verified") is not True or row.get("complete") is not True or stamp() != before
                    or list(row["independent_check"]["identity"]) != before[0]):
                raise LedgerUnavailable("Leitura integral indisponível ou inconclusiva.")
            return row["result"], before

        def reconcile(receipt, _inputs):
            if stamp() != receipt:
                return None
            with Path(source).open(encoding="utf-8") as stream:
                value = stream.read(5001)
            if len(value) > 5000 or stamp() != receipt:
                return None
            return value, receipt

        return Stage((read,), True, lambda result: result[1], reconcile)

    token = resume or "read-" + uuid4().hex
    stages = tuple(make_stage(path) for path in sources)
    subtasks = plan(sources)["subtasks"]
    budget_journal = run.budget.journal if run.budget else None
    try:
        with open_graph(graph, ledger, token, subtasks, stages, scope=["text-read-v1", session, original, sources],
                        resume=resume is not None, per_agent=per_agent, persist_deadline=True) as checkpoint:
            notify(token)
            # Só usa metadados dos alvos literais aprovados e preserva o prefixo concluído.
            current = checkpoint.order or tuple(range(1, len(sources) + 1))
            completed = current[:len(checkpoint.saved)]
            sizes = []
            for node_id in current[len(completed):]:
                source = sources[node_id - 1]
                if (not _plain_source(Path(source)) or authorize("FILE", original, "read_file", {"path": source},
                                                                  file_scope=[Path(source).parent])):
                    raise PermissionError("Leitura fora do escopo aprovado.")
                identity = file_identity(source)
                sizes.append((identity[4] if identity else 20001, node_id))
            order = PendingOrder(completed + tuple(node_id for _, node_id in sorted(sizes)))
            outputs = execute_graph(graph, subtasks, stages, checkpoint=checkpoint, pending_order=order)
            run.verified_read_batch = True
            return "\n\n".join(f"Arquivo {idx}\n{outputs[idx][0]}" for idx in sorted(outputs))
    finally:
        if run.budget:
            run.budget.journal = budget_journal
