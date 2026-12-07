"""C5: gateways compatíveis com OpenAI sob orçamento estrito, sem chamada paga para "certificar".

Antes deste módulo, qualquer gateway externo era recusado quando havia teto de custo (só Anthropic e Ollama local
reservavam). Agora um gateway entra no orçamento estrito quando TRÊS provas existem, todas locais:
  1. preço por milhão de tokens declarado pela pessoa em providers.prices (sem preço não há teto);
  2. janela máxima por requisição declarada em providers.context_limits (a reserva é o pior caso: janela inteira
     de entrada + limite de saída, ao preço declarado);
  3. conformidade observada: as últimas chamadas reais ao gateway (feitas pela pessoa fora do orçamento estrito)
     confirmaram a conclusão do fluxo ([DONE]) e informaram o uso de tokens. Basta UMA chamada sem uso informado
     para o gateway perder a admissão até voltar a provar (uso desconhecido nunca vira zero).
Nada aqui guarda chave, texto de pedido ou resposta: só o nome do modelo, o host e contadores.

A matriz (`matrix`) descreve cada provedor configurado: o que ele declara, o que foi observado e se entra no modo
estrito, para a tela de Modelos e para o relatório de entrega.
"""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
from math import ceil, isfinite
import os
from pathlib import Path
import tempfile
from threading import Lock
from urllib.parse import urlsplit

from core.atomic_io import replace_file
from core.runtime_paths import state_path
STATE = state_path("memory/gateway_conformance.json", Path(__file__).resolve().parents[1] / "memory" / "gateway_conformance.json")
MIN_OBSERVED = 3          # chamadas com uso informado antes de confiar no gateway
MAX_MODELS = 200
_LOCK = Lock()


class GatewayRefused(RuntimeError):
    """O gateway não tem prova suficiente para entrar no orçamento estrito."""


@dataclass(frozen=True)
class Reservation:
    tokens: int
    usd: float
    context_limit: int


def _key(model: str, base_url: str) -> str:
    # Conformidade pertence ao endpoint, não a todos os serviços hospedados no mesmo domínio.
    try:
        url = urlsplit(base_url or "")
        if (url.scheme.lower() not in ("http", "https") or not url.hostname
                or url.username is not None or url.password is not None or url.query or url.fragment):
            raise ValueError("endpoint inválido")
        endpoint = [url.scheme.lower(), url.hostname.lower(),
                    url.port if url.port is not None else (443 if url.scheme.lower() == "https" else 80), url.path.rstrip("/")]
    except ValueError as error:
        raise GatewayRefused("Endpoint de conformidade inválido.") from error
    identity = hashlib.sha256(json.dumps(endpoint, ensure_ascii=True).encode()).hexdigest()
    # Não reaproveita chaves legadas baseadas só no host; exige observações novas.
    return f"endpoint-v2:{identity}|{model}"


def _load(path: Path) -> dict:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _save(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".gw-", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(data, handle, ensure_ascii=False, sort_keys=True)
            handle.flush()
            os.fsync(handle.fileno())
        replace_file(tmp, path)  # OneDrive/antivírus seguram o arquivo por instantes no Windows
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def observe(model: str, base_url: str, *, completed: bool, usage_known: bool, path: Path | None = None) -> dict:
    """Registra uma chamada real. `completed` = fluxo confirmado; `usage_known` = tokens informados."""
    path = path or STATE
    key = _key(model, base_url)
    with _LOCK:
        data = _load(path)
        row = data.get(key) if isinstance(data.get(key), dict) else {}
        streak = int(row.get("streak", 0)) if type(row.get("streak")) is int else 0
        ok = bool(completed and usage_known)
        row = {
            "streak": streak + 1 if ok else 0,
            "calls": int(row.get("calls", 0) or 0) + 1,
            "missing_usage": int(row.get("missing_usage", 0) or 0) + (0 if usage_known else 1),
            "incomplete": int(row.get("incomplete", 0) or 0) + (0 if completed else 1),
        }
        data[key] = row
        if len(data) > MAX_MODELS:
            for old in sorted(data, key=lambda k: data[k].get("calls", 0))[:len(data) - MAX_MODELS]:
                data.pop(old, None)
        _save(path, data)
        return dict(row)


def observed(model: str, base_url: str, path: Path | None = None) -> dict:
    return dict(_load(path or STATE).get(_key(model, base_url)) or {})


def _context_limit(model: str):
    from core.config import get_config
    value = (get_config().get("providers.context_limits", {}) or {}).get(model)
    return value if type(value) is int and 512 <= value <= 2_000_000 else None


def reservation(model: str, *, max_tokens: int, input_bytes: int, path: Path | None = None) -> Reservation:
    """Reserva de pior caso para um gateway externo, ou GatewayRefused com o motivo exato."""
    from core.provider_registry import price, split
    target, name = split(model)
    if target.kind == "anthropic" or target.kind == "ollama":
        raise GatewayRefused("Este caminho é só para gateways compatíveis com OpenAI.")
    if type(max_tokens) is not int or max_tokens < 1:
        raise GatewayRefused("Limite de saída inválido.")
    rates = price(model)
    if rates is None and not target.local:
        raise GatewayRefused(f"{target.label}: sem preço declarado em providers.prices; o teto de custo não fecha.")
    limit = _context_limit(model)
    if limit is None:
        raise GatewayRefused(f"{target.label}: declare a janela máxima em providers.context_limits.")
    if max_tokens >= limit:
        raise GatewayRefused("Limite de saída maior que a janela declarada.")
    # Bytes UTF-8 são cota superior de tokens em qualquer tokenizador de BPE usado por esses gateways.
    if input_bytes + max_tokens + 256 > limit:
        raise GatewayRefused("O pedido excede a janela declarada do gateway.")
    if not target.local:
        seen = observed(name, target.base_url, path)
        if seen.get("streak", 0) < MIN_OBSERVED:
            raise GatewayRefused(
                f"{target.label}: o gateway ainda não provou que informa o uso de tokens "
                f"({seen.get('streak', 0)}/{MIN_OBSERVED} chamadas seguidas com uso informado). "
                "Use-o algumas vezes sem teto de custo ou escolha outro modelo.")
    usd = 0.0
    if rates is not None:
        usd = (limit - max_tokens) * rates[0] / 1_000_000 + max_tokens * rates[1] / 1_000_000
    if not isfinite(usd) or usd < 0:
        raise GatewayRefused("Preço declarado inválido.")
    return Reservation(limit, ceil(usd * 1_000_000) / 1_000_000, limit)


def matrix(path: Path | None = None) -> list[dict]:
    """Uma linha por provedor/modelo configurado: declarado x observado x admitido no modo estrito."""
    from core.config import get_config
    from core.provider_registry import capabilities, price, providers, split
    rows = []
    models = set((get_config().get("providers.prices", {}) or {}).keys())
    models |= set((get_config().get("providers.context_limits", {}) or {}).keys())
    for provider in providers().values():
        if provider.example:
            models.add(provider.example if provider.kind == "anthropic" else f"{provider.name}:{provider.example}")
    for model in sorted(m for m in models if isinstance(m, str)):
        try:
            target, name = split(model)
        except ValueError:
            continue
        caps = capabilities(model)
        row = {"model": model, "provider": target.name, "local": target.local,
               "price": price(model) is not None or target.kind == "anthropic",
               "context_limit": _context_limit(model), "tools": caps.tools, "structured": caps.structured,
               "images": caps.images}
        if target.kind == "anthropic":
            row.update(strict=True, reason="contagem exata antes do despacho")
        elif target.kind == "ollama":
            from core.config import get_config as cfg
            cap = cfg().get("execution.ollama_context_tokens", 0)
            ok = target.local and type(cap) is int and cap >= 512
            row.update(strict=ok, reason="janela local configurada" if ok else "configure ollama_context_tokens")
        else:
            row["observed"] = observed(name, target.base_url, path)
            try:
                reservation(model, max_tokens=256, input_bytes=0, path=path)
                row.update(strict=True, reason="preço, janela e uso informado comprovados")
            except GatewayRefused as error:
                row.update(strict=False, reason=str(error))
        rows.append(row)
    return rows
