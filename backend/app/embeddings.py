"""Local dense embeddings for hybrid retrieval.

Uses fastembed (ONNX Runtime on CPU), so retrieval needs no external API and the
evaluation stays free and reproducible. The model is downloaded on first use
and cached under FASTEMBED_CACHE_PATH when that is set.
"""

from __future__ import annotations

import os
from functools import lru_cache

import numpy as np

EMBEDDING_MODEL = os.getenv("NEUROTRIAL_EMBEDDING_MODEL", "BAAI/bge-small-en-v1.5")


@lru_cache(maxsize=1)
def _model():
    try:
        from fastembed import TextEmbedding
    except ImportError as exc:  # pragma: no cover - exercised only without the dependency
        raise RuntimeError(
            "Hybrid retrieval needs the 'fastembed' package. Install backend/requirements.txt "
            "or set NEUROTRIAL_RETRIEVER=bm25."
        ) from exc
    return TextEmbedding(EMBEDDING_MODEL, cache_dir=os.getenv("FASTEMBED_CACHE_PATH"))


def _normalize(vectors: np.ndarray) -> np.ndarray:
    norms = np.linalg.norm(vectors, axis=1, keepdims=True)
    norms[norms == 0] = 1.0
    return (vectors / norms).astype(np.float32)


def embed_passages(texts: list[str]) -> np.ndarray:
    if not texts:
        return np.zeros((0, 0), dtype=np.float32)
    return _normalize(np.array(list(_model().passage_embed(texts)), dtype=np.float32))


def embed_query(text: str) -> np.ndarray:
    return _normalize(np.array(list(_model().query_embed([text])), dtype=np.float32))[0]


def to_bytes(vector: np.ndarray) -> bytes:
    return np.asarray(vector, dtype=np.float32).tobytes()


def from_bytes(blob: bytes) -> np.ndarray:
    return np.frombuffer(blob, dtype=np.float32)
