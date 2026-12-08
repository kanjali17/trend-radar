"""Sentence embeddings (all-MiniLM-L6-v2, 384 dims) via fastembed's ONNX runtime.

fastembed runs the same model as sentence-transformers without pulling in torch,
which keeps the GitHub Actions job small. Tests use HashEmbedder instead.
"""
from __future__ import annotations

import hashlib
import re
from typing import Protocol

import numpy as np

DIM = 384
MODEL_NAME = "sentence-transformers/all-MiniLM-L6-v2"


class Embedder(Protocol):
    def embed(self, texts: list[str]) -> np.ndarray: ...


def normalize(m: np.ndarray) -> np.ndarray:
    norms = np.linalg.norm(m, axis=-1, keepdims=True)
    norms[norms == 0] = 1.0
    return m / norms


class MiniLMEmbedder:
    def __init__(self, cache_dir: str | None = None):
        from fastembed import TextEmbedding

        self._model = TextEmbedding(MODEL_NAME, cache_dir=cache_dir)

    def embed(self, texts: list[str]) -> np.ndarray:
        if not texts:
            return np.zeros((0, DIM), dtype=np.float32)
        vecs = np.array(list(self._model.embed(texts, batch_size=64)), dtype=np.float32)
        return normalize(vecs)


class HashEmbedder:
    """Deterministic bag-of-words embedding for tests: shared words -> high cosine."""

    def embed(self, texts: list[str]) -> np.ndarray:
        out = np.zeros((len(texts), DIM), dtype=np.float32)
        for i, text in enumerate(texts):
            for word in re.findall(r"[a-z0-9]+", text.lower()):
                if len(word) < 3:
                    continue
                h = int(hashlib.md5(word.encode()).hexdigest(), 16)
                out[i, h % DIM] += 1.0
        return normalize(out)
