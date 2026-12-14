"""
The baseline: dense retrieval over the shared chunks (local bge embeddings + exact FAISS inner-product search), filled
up to the shared context budget. Nothing graph-like, nothing tuned against the test questions.
"""
from __future__ import annotations

import time
from dataclasses import dataclass

import numpy as np

from . import config
from .chunks import Chunk, load
from .tokens import count

_model = None


def embedder():
    global _model
    if _model is None:
        import torch
        from sentence_transformers import SentenceTransformer

        _model = SentenceTransformer(config.EMBED_MODEL, device="cuda" if torch.cuda.is_available() else "cpu")
    return _model


# bge models want this prefix on queries (not on passages)
QUERY_PREFIX = "Represent this sentence for searching relevant passages: "


@dataclass
class Retrieved:
    context: str
    passages: list[dict]          # [{n, id, text, score}]
    latency_s: float


class VectorIndex:
    def __init__(self, chunks: list[Chunk] | None = None) -> None:
        import faiss

        self.chunks = chunks or load()
        cache = config.CACHE / f"emb_{config.EMBED_MODEL.replace('/', '__')}_{len(self.chunks)}.npy"
        if cache.exists():
            vecs = np.load(cache)
        else:
            cache.parent.mkdir(parents=True, exist_ok=True)
            vecs = embedder().encode([c.text for c in self.chunks], batch_size=16, normalize_embeddings=True,
                                     show_progress_bar=True).astype("float32")
            np.save(cache, vecs)
        self.index = faiss.IndexFlatIP(vecs.shape[1])
        self.index.add(vecs)

    def search(self, query: str, k: int = 20) -> list[tuple[Chunk, float]]:
        q = embedder().encode([QUERY_PREFIX + query], normalize_embeddings=True).astype("float32")
        scores, ids = self.index.search(q, k)
        return [(self.chunks[i], float(s)) for i, s in zip(ids[0], scores[0]) if i >= 0]

    def retrieve(self, query: str, budget: int = config.CONTEXT_TOKENS) -> Retrieved:
        t = time.perf_counter()
        passages, used, lines = [], 0, []
        for chunk, score in self.search(query):
            cost = count(chunk.text)
            if used + cost > budget:
                if passages:
                    break
                continue  # a single chunk over budget is skipped, never cut mid-sentence
            n = len(passages) + 1
            passages.append({"n": n, "id": chunk.id, "text": chunk.text, "score": round(score, 4)})
            lines.append(f"[{n}] {chunk.text}")
            used += cost
        return Retrieved("\n\n".join(lines), passages, time.perf_counter() - t)
