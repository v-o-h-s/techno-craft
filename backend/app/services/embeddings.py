"""Open-weight embeddings for the assistant's semantic search over calls.

Any OpenAI-compatible /embeddings endpoint works (Ollama, vLLM, TEI). The default model,
Qwen3-Embedding-0.6B, returns 1024-dimensional vectors, the size of the call_embeddings column.
"""

import logging
import time

import httpx

from app.config import get_settings

log = logging.getLogger("spectral.embeddings")

DIMS = 1024
BATCH = 64
# Qwen3-Embedding expects an instruction on queries and none on documents.
QUERY_PREFIX = "Instruct: Given a question about customer calls, retrieve the call passages that answer it\nQuery: "


class EmbeddingError(Exception):
    pass


def enabled() -> bool:
    s = get_settings()
    return bool(s.embedding_base_url and s.embedding_model)


def embed(texts: list[str], input_type: str = "document") -> list[list[float]]:
    """Embeds texts in batches; input_type is "document" for indexed text, "query" for questions."""
    if input_type == "query":
        texts = [QUERY_PREFIX + t for t in texts]
    out: list[list[float]] = []
    for i in range(0, len(texts), BATCH):
        out.extend(_batch(texts[i : i + BATCH]))
    return out


def embed_query(text: str) -> list[float]:
    return embed([text], "query")[0]


def to_pg(vec: list[float]) -> str:
    return "[" + ",".join(f"{v:.6f}" for v in vec) + "]"


def _batch(texts: list[str]) -> list[list[float]]:
    s = get_settings()
    if not enabled():
        raise EmbeddingError("EMBEDDING_BASE_URL is not set")
    url = f"{s.embedding_base_url.rstrip('/')}/embeddings"
    headers = {"Authorization": f"Bearer {s.embedding_api_key}"} if s.embedding_api_key else {}
    body = {"input": texts, "model": s.embedding_model}
    for attempt in range(5):
        try:
            r = httpx.post(url, json=body, headers=headers, timeout=60)
        except httpx.HTTPError as e:
            err = f"Could not reach the embedding endpoint: {type(e).__name__}"
        else:
            if r.status_code == 200:
                vectors = [d["embedding"] for d in sorted(r.json()["data"], key=lambda d: d["index"])]
                if vectors and len(vectors[0]) != DIMS:
                    raise EmbeddingError(f"Embedding model returned {len(vectors[0])} dimensions; the table expects {DIMS}")
                return vectors
            err = f"Embedding endpoint HTTP {r.status_code}: {r.text[:160]}"
            if r.status_code not in (429, 500, 502, 503, 504):
                raise EmbeddingError(err)
        log.warning("%s (attempt %d)", err, attempt + 1)
        time.sleep(2 * (attempt + 1))
    raise EmbeddingError(err)
