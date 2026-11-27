"""Voyage AI embeddings for the assistant's semantic search over calls."""

import logging
import time

import httpx

from app.config import get_settings

log = logging.getLogger("spectral.embeddings")

URL = "https://api.voyageai.com/v1/embeddings"
DIMS = 1024
BATCH = 64


class EmbeddingError(Exception):
    pass


def enabled() -> bool:
    return bool(get_settings().voyage_api_key)


def embed(texts: list[str], input_type: str = "document") -> list[list[float]]:
    """Embeds texts in batches; input_type is "document" for indexed text, "query" for questions."""
    out: list[list[float]] = []
    for i in range(0, len(texts), BATCH):
        out.extend(_batch(texts[i : i + BATCH], input_type))
    return out


def embed_query(text: str) -> list[float]:
    return embed([text], "query")[0]


def to_pg(vec: list[float]) -> str:
    return "[" + ",".join(f"{v:.6f}" for v in vec) + "]"


def _batch(texts: list[str], input_type: str) -> list[list[float]]:
    s = get_settings()
    if not s.voyage_api_key:
        raise EmbeddingError("VOYAGE_API_KEY is not set")
    body = {"input": texts, "model": s.voyage_model, "input_type": input_type, "output_dimension": DIMS}
    for attempt in range(5):
        try:
            r = httpx.post(URL, json=body, headers={"Authorization": f"Bearer {s.voyage_api_key}"}, timeout=60)
        except httpx.HTTPError as e:
            err = f"Could not reach Voyage: {type(e).__name__}"
        else:
            if r.status_code == 200:
                return [d["embedding"] for d in sorted(r.json()["data"], key=lambda d: d["index"])]
            err = f"Voyage HTTP {r.status_code}: {r.text[:160]}"
            if r.status_code not in (429, 500, 502, 503, 504):
                raise EmbeddingError(err)
        log.warning("%s (attempt %d)", err, attempt + 1)
        time.sleep(2 * (attempt + 1))
    raise EmbeddingError(err)
