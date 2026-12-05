"""G9/G10: atestação OFFLINE de promoções, rollbacks e instalações — cadeia de hash append-only com HMAC opcional.

Cada registro guarda só identificadores e hashes (versão, execução de avaliação, conjunto, anterior), nunca
instruções, prompts ou dados pessoais. O registro i inclui o hash do registro i-1: apagar, reordenar ou editar
qualquer linha quebra a verificação a partir dali. A "cabeça" (hash do último registro) é curta e pode ser
anotada fora da máquina (relatório, ledger, papel) para detectar reescrita total.

Autenticidade:
  - sem chave: só evidência de adulteração (tamper-evident), suficiente para auditoria local;
  - com chave HMAC (bytes passados por quem chama): só quem tem a chave produz registros válidos.
Assinatura de chave pública (verificável por terceiros) exige uma biblioteca de criptografia ou um certificado de
assinatura de código que esta máquina não tem: fica pendente, sem simulação (docs/architecture/capability-release.md).
Este módulo não cria nem guarda chave nenhuma.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import os
from pathlib import Path
import threading

KINDS = ("promocao", "rejeicao", "rollback", "instalacao", "reversao_instalacao", "reconciliacao")
GENESIS = "0" * 64
_LOCK = threading.RLock()


def pending_path(path: Path) -> Path:
    return Path(path).with_suffix('.pending.json')


def begin(path: Path, kind: str, subject: str, *, context: dict | None = None) -> None:
    """Intenção sincronizada antes da mutação. Queda mantém pendência visível à auditoria."""
    if kind not in KINDS:
        raise ValueError('Tipo de atestação desconhecido.')
    path = Path(path)
    with _LOCK:
        if not verify(path, allow_empty=True)['ok']:
            raise ValueError('Cadeia de auditoria inválida ou operação anterior pendente.')
        path.parent.mkdir(parents=True, exist_ok=True)
        with pending_path(path).open('x', encoding='utf-8') as stream:
            json.dump({'kind': kind, 'subject': subject, 'head': head(path),
                       'context': context or {}}, stream)
            stream.flush()
            os.fsync(stream.fileno())


def finish(path: Path, kind: str, subject: str) -> None:
    """Fecha a intenção após o registro final, ou após rollback comprovado da mesma candidata."""
    marker = pending_path(path)
    if not marker.exists():
        return
    pending = inspect_pending(path)
    rows = _rows(path)
    if (not pending['records'] or not rows or rows[-1].get('kind') != kind or rows[-1].get('subject') != subject
            or pending.get('subject') != subject
            or (pending.get('kind') != kind and kind not in ('rollback', 'reconciliacao'))):
        raise ValueError('Conclusão de auditoria não corresponde à intenção.')
    marker.unlink()


def inspect_pending(path: Path) -> dict:
    """Confere a cadeia e sua extensão desde a intenção; nunca aceita um término antigo."""
    if not verify(path, allow_empty=True, check_pending=False)['ok']:
        raise ValueError('Cadeia de auditoria inválida.')
    pending = json.loads(pending_path(path).read_text(encoding='utf-8'))
    if not isinstance(pending, dict) or pending.get('kind') not in KINDS or not pending.get('subject'):
        raise ValueError('Intenção de auditoria inválida.')
    rows = _rows(path)
    heads = [GENESIS] + [r['hash'] for r in rows]
    if pending.get('head') not in heads:
        raise ValueError('Cabeça da intenção não pertence à cadeia.')
    suffix = rows[heads.index(pending['head']):]
    if len(suffix) > 2 or any(r['subject'] != pending['subject'] for r in suffix):
        raise ValueError('Extensão da intenção ambígua.')
    for i, row in enumerate(suffix):
        allowed = (pending['kind'], 'reconciliacao') if i == 0 else ('reconciliacao',)
        if i == 0 and pending['kind'] == 'promocao':
            allowed += ('rollback',)
        if row['kind'] not in allowed or (i and suffix[0]['kind'] == 'reconciliacao'):
            raise ValueError('Extensão da intenção incompatível.')
    return {**pending, 'records': suffix}


def select_reconciliation(path: Path, decision: str, operator: str) -> dict:
    """Fixa a escolha humana antes de qualquer reversão; a retomada só pode repetir essa escolha."""
    with _LOCK:
        if decision not in ('concluir', 'cancelar', 'reverter') or not operator:
            raise ValueError('Escolha de reconciliação inválida.')
        pending = inspect_pending(path)
        selected = pending.get('recovery')
        if selected:
            if selected['decision'] != decision:
                raise ValueError('Reconciliação já iniciada com outra decisão.')
            return selected
        selected = {'decision': decision, 'operator': operator}
        pending.pop('records')
        pending['recovery'] = selected
        marker = pending_path(path)
        tmp = marker.with_suffix('.tmp')
        try:
            with tmp.open('w', encoding='utf-8') as stream:
                json.dump(pending, stream)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(tmp, marker)
        finally:
            tmp.unlink(missing_ok=True)
        return selected


def reconcile(path: Path, subject: str, facts: dict) -> dict:
    """Recibo final idempotente. A prova de estado é responsabilidade do Lab, não do texto do operador."""
    with _LOCK:
        pending = inspect_pending(path)
        if pending['subject'] != subject or not pending.get('recovery'):
            raise ValueError('Reconciliação sem intenção correspondente.')
        selected = pending['recovery']
        if facts.get('decisao') != selected['decision'] or facts.get('operador') != selected['operator']:
            raise ValueError('Recibo difere da escolha supervisionada.')
        records = pending['records']
        if records and records[-1]['kind'] == 'reconciliacao':
            entry = records[-1]
            if entry['facts'] != facts:
                raise ValueError('Recibo de reconciliação difere da prova atual.')
        else:
            entry = append(path, 'reconciliacao', subject, facts)
        finish(path, 'reconciliacao', subject)
        return entry


def _canonical(data: dict) -> bytes:
    return json.dumps(data, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


def digest(value) -> str:
    raw = value if isinstance(value, bytes) else _canonical(value) if isinstance(value, dict) else str(value).encode()
    return hashlib.sha256(raw).hexdigest()


def _rows(path: Path) -> list[dict]:
    try:
        return [json.loads(line) for line in Path(path).read_text(encoding="utf-8").splitlines() if line.strip()]
    except FileNotFoundError:
        return []


def head(path: Path) -> str:
    rows = _rows(path)
    return rows[-1]["hash"] if rows else GENESIS


def append(path: Path, kind: str, subject: str, facts: dict, *, key: bytes | None = None, when: str = "") -> dict:
    """Acrescenta um registro. `facts` só com ids/hashes/números (valores longos são recusados)."""
    if kind not in KINDS:
        raise ValueError("Tipo de atestação desconhecido.")
    for name, value in facts.items():
        if not isinstance(value, (str, int, float, bool)) or (isinstance(value, str) and len(value) > 160):
            raise ValueError(f"Fato '{name}' não é um identificador curto; atestação não guarda conteúdo.")
    path = Path(path)
    with _LOCK:
        if not verify(path, allow_empty=True, check_pending=False)['ok']:
            raise ValueError('Cadeia de auditoria inválida; nada foi acrescentado.')
        rows = _rows(path)
        body = {"seq": len(rows), "kind": kind, "subject": str(subject)[:160], "facts": dict(sorted(facts.items())),
                "prev": rows[-1]["hash"] if rows else GENESIS, "when": when}
        entry = {**body, "hash": digest(body)}
        if key:
            entry["mac"] = hmac.new(key, entry["hash"].encode(), hashlib.sha256).hexdigest()
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a", encoding="utf-8", newline="\n") as stream:
            stream.write(json.dumps(entry, ensure_ascii=False, sort_keys=True) + "\n")
            stream.flush()
            os.fsync(stream.fileno())
    return entry


def verify(path: Path, *, key: bytes | None = None, expected_head: str = "", allow_empty=False,
           check_pending=True) -> dict:
    """-> {ok, registros, cabeca, problemas}. Com chave, todo registro precisa de MAC válido."""
    problems, prev = [], GENESIS
    try:
        rows = _rows(path)
    except (OSError, ValueError):
        return {"ok": False, "registros": 0, "cabeca": "", "problemas": ["linha ilegível"]}
    if not rows and not allow_empty:
        problems.append('nenhuma atestação registrada')
    if check_pending and pending_path(path).exists():
        problems.append('operação com auditoria pendente; reconciliação necessária')
    for index, row in enumerate(rows):
        if not isinstance(row, dict):
            return {"ok": False, "registros": len(rows), "cabeca": "", "problemas": ['registro inválido']}
        body = {k: row.get(k) for k in ("seq", "kind", "subject", "facts", "prev", "when")}
        if row.get("seq") != index:
            problems.append(f"#{index}: sequência fora de ordem")
        if row.get("prev") != prev:
            problems.append(f"#{index}: elo com o registro anterior quebrado")
        if digest(body) != row.get("hash"):
            problems.append(f"#{index}: conteúdo alterado")
        if key is not None:
            mac = hmac.new(key, str(row.get("hash")).encode(), hashlib.sha256).hexdigest()
            if not hmac.compare_digest(mac, str(row.get("mac", ""))):
                problems.append(f"#{index}: MAC inválido ou ausente")
        prev = row.get("hash", "")
    current = rows[-1].get("hash", "") if rows else GENESIS
    if expected_head and expected_head != current:
        problems.append("cabeça diferente da anotada: registros removidos ou reescritos")
    return {"ok": not problems, "registros": len(rows), "cabeca": current, "problemas": problems}
