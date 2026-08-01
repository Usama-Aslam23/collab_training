"""Vector embeddings for opening theory hybrid retrieval (JSONL store, OpenAI)."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

_INDEX_DIR = Path(__file__).resolve().parents[1] / "index"
DEFAULT_STORE = (
    _INDEX_DIR / "embeddings_from_xml.jsonl"
    if (_INDEX_DIR / "embeddings_from_xml.jsonl").is_file()
    else _INDEX_DIR / "embeddings.jsonl"
)
DEFAULT_MODEL = "text-embedding-3-small"
BATCH_SIZE = 64

def _monorepo_root() -> Path:
    for parent in Path(__file__).resolve().parents:
        if (parent / "opening-theory" / "index").is_dir():
            return parent
        if (parent / "platform" / ".env").is_file():
            return parent
    return Path(__file__).resolve().parents[6]


_REPO_ROOT = _monorepo_root()
_ENV_CANDIDATES = (
    _REPO_ROOT / "platform" / ".env",
    _REPO_ROOT / "opening-trainer" / "backend" / ".env",
    _REPO_ROOT / "backend" / ".env",
    _REPO_ROOT / ".env",
)


def ensure_openai_env() -> None:
    """Load OPENAI_API_KEY from repo .env files if not already in the environment."""
    if os.environ.get("OPENAI_API_KEY", "").strip():
        return

    # Prefer python-dotenv if present, but don't require it.
    try:
        from dotenv import load_dotenv  # noqa: PLC0415

        for path in _ENV_CANDIDATES:
            if path.is_file():
                load_dotenv(path, override=False)
                if os.environ.get("OPENAI_API_KEY", "").strip():
                    return
    except ImportError:
        pass

    # Minimal .env parsing fallback (KEY=VALUE, optional quotes, ignores comments).
    for path in _ENV_CANDIDATES:
        if not path.is_file():
            continue
        try:
            for raw in path.read_text(encoding="utf-8").splitlines():
                line = raw.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                key, value = line.split("=", 1)
                key = key.strip()
                if key != "OPENAI_API_KEY":
                    continue
                value = value.strip().strip("\"'").strip()
                if value:
                    os.environ.setdefault("OPENAI_API_KEY", value)
                    return
        except OSError:
            continue


def cosine(a: list[float], b: list[float]) -> float:
    dot = 0.0
    na = 0.0
    nb = 0.0
    for x, y in zip(a, b):
        dot += x * y
        na += x * x
        nb += y * y
    if na <= 0 or nb <= 0:
        return 0.0
    return dot / ((na**0.5) * (nb**0.5))


class EmbeddingStore:
    """In-memory store loaded from embeddings.jsonl."""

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

    def __len__(self) -> int:
        self.load()
        return len(self._ids)

    def search(self, query_vec: list[float], *, top_k: int = 10) -> list[tuple[str, float]]:
        self.load()
        if not self._ids or not query_vec:
            return []
        scored = [(self._ids[i], cosine(query_vec, self._vectors[i])) for i in range(len(self._ids))]
        scored.sort(key=lambda x: -x[1])
        return scored[:top_k]


def openai_client():
    from openai import OpenAI  # noqa: PLC0415

    ensure_openai_env()
    key = os.environ.get("OPENAI_API_KEY", "").strip()
    if not key:
        raise RuntimeError(
            "OPENAI_API_KEY is required to build or query embeddings "
            f"(checked process env and {_ENV_CANDIDATES[0]})"
        )
    return OpenAI(api_key=key)


def embed_texts(texts: list[str], *, model: str = DEFAULT_MODEL) -> list[list[float]]:
    client = openai_client()
    out: list[list[float]] = []
    for i in range(0, len(texts), BATCH_SIZE):
        batch = texts[i : i + BATCH_SIZE]
        resp = client.embeddings.create(model=model, input=batch)
        out.extend([list(d.embedding) for d in resp.data])
    return out


def embed_query(text: str, *, model: str | None = None) -> list[float]:
    client = openai_client()
    m = model or DEFAULT_MODEL
    resp = client.embeddings.create(model=m, input=[text])
    return list(resp.data[0].embedding)


def build_store(
    records: list[dict[str, Any]],
    *,
    path: Path | None = None,
    model: str = DEFAULT_MODEL,
) -> int:
    """Embed searchable records; write one JSONL row per variation."""
    path = path or DEFAULT_STORE
    path.parent.mkdir(parents=True, exist_ok=True)

    to_embed: list[tuple[str, str]] = []
    for r in records:
        if r.get("exclude_from_rag"):
            continue
        text = (r.get("search_text") or "").strip()
        if not text:
            continue
        to_embed.append((r["id"], text))

    if not to_embed:
        return 0

    ids = [x[0] for x in to_embed]
    texts = [x[1] for x in to_embed]
    vectors = embed_texts(texts, model=model)

    with path.open("w", encoding="utf-8") as out:
        for i, vid in enumerate(ids):
            out.write(
                json.dumps(
                    {"id": vid, "model": model, "embedding": vectors[i]},
                    ensure_ascii=False,
                )
                + "\n"
            )
    return len(ids)
