"""
Hybrid retrieval over the knowledge chunks (docs/RAG_DESIGN.md, decisions 1 to 3).

* Dense: a local sentence-embedding model, exact cosine search in NumPy (about 160 chunks: no vector database needed).
* Keyword: Okapi BM25, implemented here (a few lines; no extra dependency).
* Fusion: reciprocal rank fusion, which needs no calibration between the two score scales.

The built index is cached in data/rag/ and rebuilt automatically when knowledge/ or the model changes.
"""
from __future__ import annotations

import hashlib
import json
import math
import re
import threading
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol

import numpy as np

from . import chunking
from .chunking import Chunk, chunk_directory

DEFAULT_MODEL = "intfloat/multilingual-e5-small"
RRF_K = 60
CANDIDATES = 30  # each retriever's top-N that enters the fusion

# Query/passage prefixes the model families were trained with.
PREFIXES: dict[str, tuple[str, str]] = {
    "intfloat/multilingual-e5": ("query: ", "passage: "),
    "intfloat/e5": ("query: ", "passage: "),
    "BAAI/bge": ("Represent this sentence for searching relevant passages: ", ""),
}

STOPWORDS = set("""a an and are as at be been but by can could did do does for from had has have how i if in into is it its
me my no not of on or our so such than that the their them then there these they this to was we were what when where which
who why will with would you your""".split())
TOKEN = re.compile(r"\w+", re.UNICODE)


def tokenize(text: str) -> list[str]:
    return [t for t in TOKEN.findall(text.lower()) if t not in STOPWORDS and (len(t) > 1 or t.isdigit())]


class BM25:
    """Okapi BM25 (k1 = 1.5, b = 0.75) over pre-tokenised documents."""

    def __init__(self, docs: list[list[str]], k1: float = 1.5, b: float = 0.75):
        self.k1, self.b = k1, b
        self.tf = [Counter(d) for d in docs]
        self.len = np.array([len(d) for d in docs], dtype=np.float64)
        self.avg = float(self.len.mean()) if len(docs) else 0.0
        df = Counter(t for d in docs for t in set(d))
        n = len(docs)
        self.idf = {t: math.log(1 + (n - f + 0.5) / (f + 0.5)) for t, f in df.items()}

    def scores(self, query: list[str]) -> np.ndarray:
        out = np.zeros(len(self.tf))
        for t in set(query):
            idf = self.idf.get(t)
            if idf is None:
                continue
            for i, tf in enumerate(self.tf):
                f = tf.get(t, 0)
                if f:
                    out[i] += idf * f * (self.k1 + 1) / (f + self.k1 * (1 - self.b + self.b * self.len[i] / self.avg))
        return out


class Embedder(Protocol):
    name: str

    def encode(self, texts: list[str], kind: str) -> np.ndarray: ...


class SentenceEmbedder:
    """Wraps a sentence-transformers model; returns L2-normalised float32 vectors. Loaded on first use."""

    def __init__(self, name: str = DEFAULT_MODEL, device: str = "cpu"):
        self.name, self.device = name, device
        self._model = None
        self._lock = threading.Lock()
        self.query_prefix, self.passage_prefix = next(
            (v for k, v in PREFIXES.items() if name.startswith(k)), ("", ""))

    def _load(self):
        if self._model is None:
            from sentence_transformers import SentenceTransformer

            self._model = SentenceTransformer(self.name, device=self.device)
        return self._model

    def encode(self, texts: list[str], kind: str) -> np.ndarray:
        prefix = self.query_prefix if kind == "query" else self.passage_prefix
        with self._lock:  # one encode at a time: the model is shared by all requests
            model = self._load()
            vecs = model.encode([prefix + t for t in texts], batch_size=32, normalize_embeddings=True,
                                convert_to_numpy=True, show_progress_bar=False)
        return np.asarray(vecs, dtype=np.float32)


@dataclass
class Hit:
    chunk: Chunk
    score: float          # fused (reciprocal rank) score
    dense: float          # cosine similarity
    keyword: float        # BM25 score
    dense_rank: int | None
    keyword_rank: int | None


def corpus_fingerprint(kb_dir: Path, model_name: str) -> str:
    """Changes whenever the documents, the model, or the chunking rules change."""
    rules = (chunking.VERSION, chunking.MAX_WORDS, chunking.WINDOW_WORDS, chunking.OVERLAP_WORDS, chunking.MIN_WORDS)
    h = hashlib.sha256(f"{model_name}|{rules}".encode())
    for p in sorted(kb_dir.glob("*.md")):
        if p.name != "SOURCES.md":
            h.update(p.name.encode())
            h.update(p.read_bytes())
    return h.hexdigest()[:16]


class RagIndex:
    def __init__(self, chunks: list[Chunk], vectors: np.ndarray, embedder: Embedder, fingerprint: str = ""):
        if len(chunks) != len(vectors):
            raise ValueError("one vector per chunk")
        self.chunks, self.vectors, self.embedder, self.fingerprint = chunks, vectors, embedder, fingerprint
        self.bm25 = BM25([tokenize(c.embed_text) for c in chunks])

    # ---- building and caching -------------------------------------------------------------------------
    @classmethod
    def build(cls, kb_dir: Path, embedder: Embedder) -> "RagIndex":
        chunks = chunk_directory(kb_dir)
        if not chunks:
            raise ValueError(f"no documents in {kb_dir}")
        vectors = embedder.encode([c.embed_text for c in chunks], kind="passage")
        return cls(chunks, vectors, embedder, corpus_fingerprint(kb_dir, embedder.name))

    def save(self, out_dir: Path) -> None:
        out_dir.mkdir(parents=True, exist_ok=True)
        np.save(out_dir / "vectors.npy", self.vectors)
        (out_dir / "chunks.json").write_text(json.dumps([c.to_dict() for c in self.chunks], ensure_ascii=False), encoding="utf-8")
        (out_dir / "meta.json").write_text(json.dumps({"model": self.embedder.name, "fingerprint": self.fingerprint,
                                                       "chunks": len(self.chunks), "dims": int(self.vectors.shape[1])}),
                                           encoding="utf-8")

    @classmethod
    def load_or_build(cls, kb_dir: Path, cache_dir: Path, embedder: Embedder) -> "RagIndex":
        """Use the cache only if it was built from exactly this corpus with exactly this model."""
        fp = corpus_fingerprint(kb_dir, embedder.name)
        try:
            meta = json.loads((cache_dir / "meta.json").read_text(encoding="utf-8"))
            if meta.get("fingerprint") == fp and meta.get("model") == embedder.name:
                chunks = [Chunk(**d) for d in json.loads((cache_dir / "chunks.json").read_text(encoding="utf-8"))]
                return cls(chunks, np.load(cache_dir / "vectors.npy"), embedder, fp)
        except (OSError, ValueError, TypeError, KeyError):
            pass
        index = cls.build(kb_dir, embedder)
        try:
            index.save(cache_dir)
        except OSError:
            pass  # a read-only disk only costs a rebuild next start
        return index

    # ---- search ---------------------------------------------------------------------------------------
    def search(self, query: str, k: int = 6) -> list[Hit]:
        query = query.strip()
        if not query:
            return []
        qv = self.embedder.encode([query], kind="query")[0]
        dense = self.vectors @ qv
        keyword = self.bm25.scores(tokenize(query))
        n = min(CANDIDATES, len(self.chunks))
        d_order = np.argsort(-dense)[:n]
        k_order = [i for i in np.argsort(-keyword)[:n] if keyword[i] > 0]
        d_rank = {int(i): r for r, i in enumerate(d_order)}
        k_rank = {int(i): r for r, i in enumerate(k_order)}
        fused: dict[int, float] = {}
        for ranks in (d_rank, k_rank):
            for i, r in ranks.items():
                fused[i] = fused.get(i, 0.0) + 1.0 / (RRF_K + r + 1)
        best = sorted(fused, key=lambda i: (-fused[i], -dense[i]))[:k]
        return [Hit(self.chunks[i], fused[i], float(dense[i]), float(keyword[i]), d_rank.get(i), k_rank.get(i)) for i in best]

    def stats(self) -> dict[str, Any]:
        return {"model": self.embedder.name, "chunks": len(self.chunks), "documents": len({c.doc_id for c in self.chunks}),
                "dims": int(self.vectors.shape[1]), "fingerprint": self.fingerprint}
