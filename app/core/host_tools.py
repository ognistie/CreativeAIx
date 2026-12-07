"""Ferramentas do host que algumas provas exigem (PowerShell 7.4+, Node).

Ausência de ferramenta é dependência de ambiente, não defeito do código: o teste pula com a marca
ENVIRONMENT_MARK e o gate lista a prova como não executada (bloqueia MAIN_READY). Em CI, ou com
CREATIVE_AIX_REQUIRE_ENV=1, a ausência é falha — a prova não pode sumir em silêncio.
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
from functools import lru_cache

ENVIRONMENT_MARK = "AMBIENTE AUSENTE:"


def strict_environment() -> bool:
    return bool(os.environ.get("CI") or os.environ.get("GITHUB_ACTIONS")
                or os.environ.get("CREATIVE_AIX_REQUIRE_ENV") == "1")


@lru_cache(maxsize=None)
def powershell7(minimum: tuple[int, int] = (7, 4)) -> str | None:
    """Caminho do pwsh com versão >= minimum, ou None."""
    path = shutil.which("pwsh")
    if not path:
        return None
    try:
        out = subprocess.run([path, "-NoProfile", "-NonInteractive", "-Command", "$PSVersionTable.PSVersion.ToString()"],
                             capture_output=True, text=True, timeout=20).stdout
    except (OSError, subprocess.SubprocessError):
        return None
    found = re.match(r"\s*(\d+)\.(\d+)", out or "")
    return path if found and (int(found[1]), int(found[2])) >= minimum else None


def require(tool: str, path: str | None) -> str:
    """Para setUpClass: devolve o caminho, ou pula com a marca de ambiente (falha em ambiente estrito)."""
    if path:
        return path
    reason = f"{ENVIRONMENT_MARK} {tool}"
    if strict_environment():
        raise RuntimeError(reason + " (obrigatório neste ambiente)")
    import unittest
    raise unittest.SkipTest(reason)


def require_powershell7() -> str:
    return require("PowerShell 7.4+ (pwsh)", powershell7())
