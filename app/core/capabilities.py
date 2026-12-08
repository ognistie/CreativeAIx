"""Catálogo único do que o app consegue fazer AGORA, com o estado de cada capacidade.

Cada linha sai de um sinal real (provedor e modelo da conversa, modo offline, biblioteca instalada, CLI encontrada),
nunca de texto de prompt. Estados:
- disponivel: implementada, configurada e autorizada;
- nao_configurado: existe no app, mas falta instalar/escolher algo (modelo, biblioteca, CLI);
- nao_autorizado: existe e está configurada, mas a pessoa desligou (modo offline, busca desligada);
- nao_implementado: o app não tem essa capacidade.
A Conversa recebe o resumo no system prompt para não negar o que existe nem prometer o que não existe.
"""
from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from importlib.util import find_spec

AVAILABLE, NOT_CONFIGURED, NOT_AUTHORIZED, NOT_IMPLEMENTED = (
    "disponivel", "nao_configurado", "nao_autorizado", "nao_implementado")


@dataclass(frozen=True)
class Capability:
    key: str
    label: str
    status: str
    how: str = ""          # como a Conversa usa (ferramenta ou rota)
    reason: str = ""       # por que não está disponível


def _installed(module: str) -> bool:
    try:
        return find_spec(module) is not None
    except (ImportError, ValueError):
        return False


@lru_cache(maxsize=4)
def _cli(tool: str) -> bool:
    """CLI encontrada (busca no disco uma vez por processo; a instalação não muda durante a conversa)."""
    from core.coding_agents import executable
    from core.config import get_config
    return bool(executable(tool, get_config().get("coding_agents", {}) or {}))


def catalog(model: str) -> list[Capability]:
    from core.config import get_config
    from core.egress import offline
    from core.provider_registry import capabilities, provider_of
    cfg = get_config()
    caps = capabilities(model)
    anthropic = provider_of(model).kind == "anthropic"
    is_offline = offline()
    rows = [
        Capability("conversa", "conversar, explicar, raciocinar, calcular e escrever", AVAILABLE, "resposta direta"),
        Capability("ler_arquivos", "ler e analisar pastas e arquivos (texto, código, PDF, DOCX, XLSX, PPTX)",
                   AVAILABLE, "listar_pasta, ler_arquivo, buscar_arquivos"),
    ]
    if not (caps.images and anthropic):
        rows.append(Capability("ver_imagens", "ver e analisar imagens (PNG, JPG, GIF, WebP)", NOT_CONFIGURED,
                               reason=f"o modelo da conversa ({model}) não recebe imagens por aqui"))
    else:
        rows.append(Capability("ver_imagens", "ver e analisar imagens (PNG, JPG, GIF, WebP)", AVAILABLE, "ver_imagem"))
    if not caps.server_tools:
        web = Capability("busca_web", "pesquisar na web com fontes", NOT_CONFIGURED,
                         reason="o provedor do modelo não tem busca do servidor")
    elif is_offline:
        web = Capability("busca_web", "pesquisar na web com fontes", NOT_AUTHORIZED, reason="modo offline ligado")
    elif cfg.get("chat.web_search", True) is False:
        web = Capability("busca_web", "pesquisar na web com fontes", NOT_AUTHORIZED,
                         reason="busca na web desligada (chat.web_search)")
    else:
        web = Capability("busca_web", "pesquisar na web com fontes", AVAILABLE, "web_search")
    rows.append(web)
    pdf = _installed("PySide6")
    rows.append(Capability(
        "documentos", "criar documentos " + ("PDF, " if pdf else "") + "DOCX, PPTX, XLSX, Markdown, CSV e JSON",
        AVAILABLE, "executar_no_computador (o arquivo é gerado e conferido localmente)",
        "" if pdf else "PDF precisa do PySide6 instalado"))
    rows.append(Capability("projetos", "criar sites, scripts e projetos de código; editar arquivos", AVAILABLE,
                           "executar_no_computador"))
    rows.append(Capability("computador", "abrir programas e sites, operar janelas e o navegador", AVAILABLE,
                           "executar_no_computador (ações sensíveis pedem confirmação)"))
    for tool, label in (("claude", "Claude Code"), ("codex", "Codex")):
        found = _cli(tool)
        rows.append(Capability(f"cli_{tool}", f"programar com o {label} (quando a pessoa pede pelo nome)",
                               AVAILABLE if found else NOT_CONFIGURED, "executar_no_computador" if found else "",
                               "" if found else f"{label} não encontrado neste computador"))
    rows.append(Capability("voz", "ouvir e falar (microfone e voz)",
                           AVAILABLE if _installed("faster_whisper") else NOT_CONFIGURED, "modo voz do app",
                           "" if _installed("faster_whisper") else "reconhecimento de fala não instalado"))
    rows.append(Capability("gerar_imagens", "gerar ou editar imagens", NOT_IMPLEMENTED,
                           reason="nenhum gerador de imagem integrado; dá para criar gráficos em documentos e "
                                  "planilhas ou desenhos em SVG/HTML num projeto"))
    rows.append(Capability("audio_arquivo", "transcrever arquivos de áudio ou vídeo", NOT_IMPLEMENTED,
                           reason="a transcrição só funciona ao vivo, pelo microfone"))
    return rows


def prompt_block(model: str) -> str:
    """Resumo para o system prompt da Conversa (estável enquanto modelo e configuração não mudam: fica em cache)."""
    rows = catalog(model)
    ready = [f"- {c.label} ({c.how})" for c in rows if c.status == AVAILABLE]
    missing = [f"- {c.label}: {c.reason}" for c in rows if c.status != AVAILABLE]
    notes = [f"- {c.label}: {c.reason}" for c in rows if c.status == AVAILABLE and c.reason]
    out = ["Capacidades do app agora (fonte: configuração e instalação reais). Use para decidir o que fazer e para "
           "responder sobre o que você consegue; não negue o que está disponível e não prometa o que não está:",
           *ready]
    if missing or notes:
        out += ["Indisponível ou limitado (diga o motivo e ofereça a alternativa mais próxima):", *missing, *notes]
    return "\n".join(out)
