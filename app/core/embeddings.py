"""G3: backend OPCIONAL de embeddings multilíngues locais, com versão do modelo e fallback lexical explícito.

Nada é baixado nem instalado: o backend só existe se a pessoa configurar `memory.embeddings_model` com uma pasta
local de modelo sentence-transformers JÁ presente na máquina e o pacote já estiver instalado. Sem isso,
`backend()` devolve None e quem recupera usa o ranking lexical/BM25, dizendo que usou ("fallback_lexical").
O índice guarda a identidade do modelo (nome + dimensão + hash do config): trocar de modelo invalida o índice,
nunca mistura vetores de modelos diferentes.
"""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import importlib.util
import json
from math import sqrt
from pathlib import Path


@dataclass(frozen=True)
class Backend:
    model_path: str
    version: str                 # identidade do modelo: invalida índices de outra versão
    dim: int
    _model: object = None

    def encode(self, texts: list[str]) -> list[list[float]]:
        vectors = self._model.encode(list(texts), normalize_embeddings=True)   # type: ignore[union-attr]
        return [list(map(float, v)) for v in vectors]


def _model_version(folder: Path) -> str:
    digest = hashlib.sha256()
    for name in ("config.json", "modules.json", "sentence_bert_config.json"):
        path = folder / name
        if path.is_file():
            digest.update(name.encode() + path.read_bytes())
    return folder.name + "-" + digest.hexdigest()[:16]


def status() -> dict:
    """O que existe nesta máquina, sem carregar nada pesado."""
    from core.config import get_config
    configured = str(get_config().get("memory.embeddings_model", "") or "")
    package = importlib.util.find_spec("sentence_transformers") is not None
    folder = Path(configured) if configured else None
    present = bool(folder and folder.is_dir() and (folder / "config.json").is_file())
    reason = ("" if package and present else
              "modelo local não configurado (memory.embeddings_model)" if not configured else
              "pasta do modelo ausente ou incompleta" if not present else "pacote sentence-transformers ausente")
    return {"configured": configured, "package": package, "model_present": present, "available": not reason,
            "reason": reason, "mode": "embeddings" if not reason else "fallback_lexical"}


def backend():
    """Backend carregado ou None (fallback lexical). Só usa arquivos locais (local_files_only)."""
    info = status()
    if not info["available"]:
        return None
    from sentence_transformers import SentenceTransformer        # pragma: no cover - depende de modelo local
    folder = Path(info["configured"])
    model = SentenceTransformer(str(folder), device="cpu", local_files_only=True)
    return Backend(str(folder), _model_version(folder), int(model.get_sentence_embedding_dimension()), model)


def cosine(a, b) -> float:
    dot = sum(x * y for x, y in zip(a, b))
    na, nb = sqrt(sum(x * x for x in a)), sqrt(sum(y * y for y in b))
    return dot / (na * nb) if na and nb else 0.0


class VectorIndex:
    """Índice em memória versionado pelo modelo. `save`/`load` recusam outra versão."""

    def __init__(self, version: str, dim: int):
        self.version, self.dim, self.rows = version, dim, {}

    def upsert(self, key: str, vector) -> None:
        if len(vector) != self.dim:
            raise ValueError("Dimensão do vetor diferente da do modelo do índice.")
        self.rows[key] = list(vector)

    def remove(self, key: str) -> None:
        self.rows.pop(key, None)

    def search(self, vector, k: int = 5) -> list[tuple[str, float]]:
        scored = [(key, cosine(vector, row)) for key, row in self.rows.items()]
        return sorted(scored, key=lambda r: (-r[1], r[0]))[:k]

    def save(self, path: Path) -> None:
        Path(path).write_text(json.dumps({"version": self.version, "dim": self.dim, "rows": self.rows}),
                              encoding="utf-8")

    @classmethod
    def load(cls, path: Path, version: str) -> "VectorIndex | None":
        try:
            data = json.loads(Path(path).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None
        if data.get("version") != version:
            return None                                         # modelo trocou: reindexar
        index = cls(version, int(data["dim"]))
        index.rows = {k: list(v) for k, v in data.get("rows", {}).items()}
        return index
