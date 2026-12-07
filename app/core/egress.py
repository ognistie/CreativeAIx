"""Política local para chamadas aos serviços remotos controlados pelo app."""


class EgressDenied(RuntimeError):
    pass


def web_url(url, *, assume_https=False):
    """URL navegável pelo app: só http(s) com host e sem credenciais embutidas (ou about:blank).
    file://, javascript:, data:, chrome:// e user:senha@host devolvem None antes de qualquer navegação."""
    from urllib.parse import urlsplit
    if not isinstance(url, str) or not url or any(char.isspace() or ord(char) < 32 for char in url):
        return None
    if url == "about:blank":
        return url
    if assume_https and "://" not in url and not url.lower().startswith(("javascript:", "data:", "file:", "about:")):
        url = "https://" + url
    try:
        parsed = urlsplit(url)
        host = parsed.hostname
    except ValueError:
        return None
    if parsed.scheme.lower() not in ("http", "https") or not host or parsed.username or parsed.password or "@" in parsed.netloc:
        return None
    return url


def offline() -> bool:
    from core.config import get_config

    return get_config().get("privacy.offline", False) is True


def require_online(service: str) -> None:
    if offline():
        raise EgressDenied(f"Modo offline: {service} indisponível.")
