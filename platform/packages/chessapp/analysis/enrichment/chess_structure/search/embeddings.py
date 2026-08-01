"""Embeddings for structure-theory hybrid search."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

_INDEX_DIR = Path(__file__).resolve().parents[1] / "index"
DEFAULT_STORE = _INDEX_DIR / "structure_embeddings.jsonl"
DEFAULT_MODEL = "text-embedding-3-small"
BATCH_SIZE = 64

_REPO_ROOT = Path(__file__).resolve().parents[2]
_ENV_CANDIDATES = (
    _REPO_ROOT / "opening-trainer" / "backend" / ".env",
    _REPO_ROOT / "backend" / ".env",
    _REPO_ROOT / ".env",
)


def ensure_openai_env() -> None:
    if os.environ.get("OPENAI_API_KEY", "").strip():
        return
    try:
        from dotenv import load_dotenv  # noqa: PLC0415

        for path in _ENV_CANDIDATES:
            if path.is_file():
                load_dotenv(path, override=False)
                if os.environ.get("OPENAI_API_KEY", "").strip():
                    return
    except ImportError:
        pass
    for path in _ENV_CANDIDATES:
        if not path.is_file():
            continue
        for raw in path.read_text(encoding="utf-8").splitlines():
            line = raw.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, val = line.split("=", 1)
            if key.strip() != "OPENAI_API_KEY":
                continue
            val = val.strip().strip("\"'")
            if val:
                os.environ.setdefault("OPENAI_API_KEY", val)
                return


def cosine(a: list[float], b: list[float]) -> float:
    dot = na = nb = 0.0
    for x, y in zip(a, b):
        dot += x * y
        na += x * x
        nb += y * y
    if na <= 0 or nb <= 0:
        return 0.0
    return dot / ((na**0.5) * (nb**0.5))


class EmbeddingStore:
    def __init__(self, path: Path | None = None) -> None:
        self.path = path or DEFAULT_STORE
        self.model: str | None = None
        self._ids: list[str] = []
        self._vectors: list[list[float]] = []
        self._loaded = False

    @property
    def available(self) -> bool:
        return self.path.is_file() and self.path.stat().st_size > 0

    def load(self) -> None:
        if self._loaded or not self.available:
            return
        self._ids = []
        self._vectors = []
        with self.path.open(encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                row = json.loads(line)
                if self.model is None:
                    self.model = row.get("model") or DEFAULT_MODEL
                self._ids.append(row["id"])
                self._vectors.append(row["embedding"])
        self._loaded = True

    def search(self, query_vec: list[float], *, top_k: int = 10) -> list[tuple[str, float]]:
        self.load()
        if not self._ids:
            return []
        scored = [(self._ids[i], cosine(query_vec, self._vectors[i])) for i in range(len(self._ids))]
        scored.sort(key=lambda x: -x[1])
        return scored[:top_k]


def embed_query(text: str, *, model: str | None = None) -> list[float]:
    from openai import OpenAI  # noqa: PLC0415

    ensure_openai_env()
    key = os.environ.get("OPENAI_API_KEY", "").strip()
    if not key:
        raise RuntimeError("OPENAI_API_KEY required for structure embeddings")
    m = model or DEFAULT_MODEL
    client = OpenAI(api_key=key)
    resp = client.embeddings.create(model=m, input=[text])
    return list(resp.data[0].embedding)


def embed_texts(texts: list[str], *, model: str = DEFAULT_MODEL) -> list[list[float]]:
    from openai import OpenAI  # noqa: PLC0415

    ensure_openai_env()
    client = OpenAI(api_key=os.environ["OPENAI_API_KEY"])
    out: list[list[float]] = []
    for i in range(0, len(texts), BATCH_SIZE):
        batch = texts[i : i + BATCH_SIZE]
        resp = client.embeddings.create(model=model, input=batch)
        out.extend([list(d.embedding) for d in resp.data])
    return out


def build_embedding_store(
    chunks: list[dict[str, Any]],
    *,
    path: Path | None = None,
    model: str = DEFAULT_MODEL,
) -> int:
    path = path or DEFAULT_STORE
    path.parent.mkdir(parents=True, exist_ok=True)
    pairs = [(c["id"], c["search_text"]) for c in chunks if c.get("search_text")]
    if not pairs:
        return 0
    ids = [p[0] for p in pairs]
    texts = [p[1] for p in pairs]
    vectors = embed_texts(texts, model=model)
    with path.open("w", encoding="utf-8") as out:
        for i, cid in enumerate(ids):
            out.write(
                json.dumps({"id": cid, "model": model, "embedding": vectors[i]}, ensure_ascii=False)
                + "\n"
            )
    return len(ids)
