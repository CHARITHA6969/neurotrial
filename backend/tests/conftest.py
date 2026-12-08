"""Shared fixtures.

Unit tests replace the real embedding model with a tiny deterministic one so they
run offline in milliseconds. The retrieval eval (evals/run_eval.py) is what
exercises the real model.
"""

import hashlib
import re

import numpy as np
import pytest

from app import embeddings

DIMENSIONS = 4096  # wide enough that unrelated test words never share a slot
# Toy synonym table so tests can show dense retrieval bridging vocabulary gaps.
SYNONYMS = {"swelling": "edema", "sleepy": "somnolence", "drowsy": "somnolence"}


def _fake_vector(text: str) -> np.ndarray:
    vector = np.zeros(DIMENSIONS, dtype=np.float32)
    for token in re.findall(r"[a-z0-9]+", text.lower()):
        token = SYNONYMS.get(token, token)
        index = int(hashlib.md5(token.encode()).hexdigest(), 16) % DIMENSIONS
        vector[index] += 1.0
    norm = np.linalg.norm(vector)
    return vector / norm if norm else vector


class FakeEmbedder:
    def __init__(self):
        self.passage_calls = 0

    def embed_passages(self, texts):
        self.passage_calls += 1
        return np.array([_fake_vector(t) for t in texts], dtype=np.float32)

    def embed_query(self, text):
        return _fake_vector(text)


@pytest.fixture(autouse=True)
def fake_embeddings(monkeypatch):
    fake = FakeEmbedder()
    monkeypatch.setattr(embeddings, "embed_passages", fake.embed_passages)
    monkeypatch.setattr(embeddings, "embed_query", fake.embed_query)
    return fake
