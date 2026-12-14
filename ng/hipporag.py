"""
HippoRAG-2-style retrieval over the graph SelfGraph extracted into HydraDB, plus the shared reranker.

What changed from ppr.py (the first PPR arm, which only tied with vector), each from the HippoRAG 2 ablations:
  * seeds come from query-to-TRIPLE similarity (a relation "a -[type]-> b" written out as text), not from matching the
    question to single entity names. Entity-name seeding was the weak variant in the paper.
  * synonym edges join entities whose names embed close together (cosine >= SYN_THRESHOLD), so "PD-1" and
    "programmed death-1" share mass.
  * every passage node gets a small reset weight from its dense score (passage_weight), as in HippoRAG 2.

Arms built here (the answer prompt, model and 2,000-token budget are the same for every arm):
  vector_rr  dense top-K  -> cross-encoder rerank -> fill          (the strong vector baseline)
  hippo      PPR ranking  -> fill                                 (graph alone)
  graph_rr   RRF(dense top-K, PPR top-K) -> same reranker -> fill (graph adds candidates the dense list missed)

vector_rr and graph_rr use the same reranker on the same cached scores, so the only difference between them is the
candidate pool the graph contributes.
"""
from __future__ import annotations

import hashlib
import json
import sqlite3
import threading
import time
from collections import defaultdict

import numpy as np
import scipy.sparse as sp

from . import config
from .chunks import load
from .graphchunks import _fill
from .ppr import SNAPSHOT, Retrieved
from .vector import QUERY_PREFIX, VectorIndex, embedder

SYN_THRESHOLD = 0.88
RERANK_MODEL = "cross-encoder/ms-marco-MiniLM-L-12-v2"
RRF_K = 60


class Reranker:
    """One cross-encoder for every arm. Scores are cached per (query, chunk) so arms share them and reruns are free."""

    def __init__(self) -> None:
        import torch
        from sentence_transformers import CrossEncoder

        # Same weights on either device, so cached scores stay valid when the GPU is used.
        device = "cuda" if torch.cuda.is_available() else "cpu"
        self.model = CrossEncoder(RERANK_MODEL, device=device, max_length=512)
        config.CACHE.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(config.CACHE / "rerank.sqlite", check_same_thread=False)
        self.db.execute("CREATE TABLE IF NOT EXISTS s (k TEXT PRIMARY KEY, v REAL)")
        self.lock = threading.Lock()

    def scores(self, query: str, chunk_ids: list[str], texts: list[str]) -> list[float]:
        keys = [hashlib.sha1(f"{RERANK_MODEL}|{query}|{cid}".encode()).hexdigest() for cid in chunk_ids]
        with self.lock:
            got = dict(self.db.execute(f"SELECT k, v FROM s WHERE k IN ({','.join('?' * len(keys))})", keys).fetchall())
        todo = [i for i, k in enumerate(keys) if k not in got]
        if todo:
            vals = self.model.predict([(query, texts[i]) for i in todo], batch_size=16, show_progress_bar=False)
            with self.lock:
                self.db.executemany("INSERT OR REPLACE INTO s VALUES (?, ?)",
                                    [(keys[i], float(v)) for i, v in zip(todo, vals)])
                self.db.commit()
            for i, v in zip(todo, vals):
                got[keys[i]] = float(v)
        return [got[k] for k in keys]


_reranker: Reranker | None = None


def reranker() -> Reranker:
    global _reranker
    if _reranker is None:
        _reranker = Reranker()
    return _reranker


class HippoGraph:
    def __init__(self, damping: float = 0.5, top_triples: int = 5, passage_weight: float = 0.05) -> None:
        self.damping, self.k_t, self.pw = damping, top_triples, passage_weight
        self.chunks = load()
        self.pos = {c.id: i for i, c in enumerate(self.chunks)}
        self.vector = VectorIndex(self.chunks)
        rows = json.loads(SNAPSHOT.read_text(encoding="utf-8"))

        ents = [r["props"] for r in rows if r["kind"] == "node" and r.get("label") == "Entity"]
        self.ent_ids = [e["id"] for e in ents]
        self.ent_names = [e.get("name") or e["id"].split(":", 1)[-1] for e in ents]
        eidx = {e: i for i, e in enumerate(self.ent_ids)}
        n_e, n_p = len(ents), len(self.chunks)
        self.n_e = n_e

        rels = [r for r in rows if r["kind"] == "edge" and r["from_label"] == "Entity" and r["to_label"] == "Entity"
                and r["props"].get("is_current", True) and r["from_id"] in eidx and r["to_id"] in eidx
                and r["from_id"] != r["to_id"]]
        rel_ends = {r["props"]["id"]: (eidx[r["from_id"]], eidx[r["to_id"]], r["type"]) for r in rels}
        # one text per distinct triple: what the query is matched against
        seen: dict[tuple[int, int, str], int] = {}
        for a, b, t in rel_ends.values():
            seen.setdefault((a, b, t), len(seen))
        self.triples = list(seen)
        self.triple_text = [f"{self.ent_names[a]} {t.lower().replace('_', ' ')} {self.ent_names[b]}"
                            for a, b, t in self.triples]

        edges: dict[tuple[int, int], float] = defaultdict(float)
        for a, b, _t in self.triples:
            edges[(a, b)] += 1.0
        ent_chunks: dict[int, set[int]] = defaultdict(set)
        for r in rows:
            if r["kind"] == "node" and r.get("label") == "Evidence":
                p = r["props"]
                c = self.pos.get(p.get("source_id"))
                if c is None:
                    continue
                tid = p.get("target_id")
                targets = [eidx[tid]] if tid in eidx else list(rel_ends.get(tid, ())[:2])
                for t in targets:
                    ent_chunks[t].add(c)
        for e, cs in ent_chunks.items():
            for c in cs:
                edges[(e, n_e + c)] += 1.0

        self.ent_vecs = self._embed(self.ent_names, "ent")
        self.triple_vecs = self._embed(self.triple_text, "triple")
        syn = 0
        sims = self.ent_vecs @ self.ent_vecs.T
        np.fill_diagonal(sims, 0)
        for a, b in zip(*np.nonzero(np.triu(sims) >= SYN_THRESHOLD)):
            edges[(int(a), int(b))] += 1.0
            syn += 1
        del sims

        n = n_e + n_p
        ii, jj, ww = [], [], []
        for (a, b), w in edges.items():
            ii += [a, b]; jj += [b, a]; ww += [w, w]
        adj = sp.csr_matrix((ww, (ii, jj)), shape=(n, n))
        deg = np.asarray(adj.sum(axis=1)).ravel()
        deg[deg == 0] = 1.0
        self.PT = (sp.diags(1.0 / deg) @ adj).T.tocsr()
        print(f"[hippo] {n_e} entities, {len(self.triples)} triples, {syn} synonym edges, {n_p} passages", flush=True)

    @staticmethod
    def _embed(texts: list[str], kind: str) -> np.ndarray:
        digest = hashlib.sha1("\n".join(texts).encode()).hexdigest()[:12]
        cache = config.CACHE / f"{kind}_emb_{digest}.npy"
        if cache.exists():
            return np.load(cache)
        vecs = embedder().encode(texts, batch_size=64, normalize_embeddings=True, show_progress_bar=False).astype("float32")
        np.save(cache, vecs)
        return vecs

    def rank(self, query: str) -> tuple[list[int], list[str], list[tuple[int, float]]]:
        """Passage order by PPR mass, the top facts used as seeds, and the dense list (computed once, reused)."""
        q = embedder().encode([QUERY_PREFIX + query], normalize_embeddings=True).astype("float32")[0]
        tsims = self.triple_vecs @ q
        top_t = np.argsort(-tsims)[: self.k_t]
        reset = np.zeros(self.PT.shape[0], dtype="float64")
        for t in top_t:
            a, b, _ = self.triples[t]
            w = max(float(tsims[t]), 0.0)
            reset[a] += w
            reset[b] += w
        dense = [(self.pos[c.id], s) for c, s in self.vector.search(query, k=len(self.chunks))]
        ds = np.array([s for _, s in dense])
        lo, hi = ds.min(), ds.max()
        for i, s in dense:
            reset[self.n_e + i] += self.pw * (s - lo) / (hi - lo + 1e-9)
        reset /= reset.sum()
        x = reset.copy()
        for _ in range(30):
            x = (1 - self.damping) * reset + self.damping * (self.PT @ x)
        order = list(np.argsort(-x[self.n_e:]))
        facts = [self.triple_text[t] for t in top_t]
        return order, facts, dense

    # ---- arms ---------------------------------------------------------------------------------------------------
    def _rerank_fill(self, query: str, cands: list[int], facts: list[str], budget: int) -> tuple:
        sc = reranker().scores(query, [self.chunks[i].id for i in cands], [self.chunks[i].text for i in cands])
        order = [i for _, i in sorted(zip(sc, cands), key=lambda p: -p[0])]
        return _fill(self.chunks, order, facts, budget)

    def vector_rr(self, query: str, budget: int = config.CONTEXT_TOKENS, k: int = 20) -> Retrieved:
        t = time.perf_counter()
        cands = [self.pos[c.id] for c, _ in self.vector.search(query, k=k)]
        context, passages, kept = self._rerank_fill(query, cands, [], budget)
        return Retrieved(context, passages, kept, [], time.perf_counter() - t)

    def hippo(self, query: str, budget: int = config.CONTEXT_TOKENS) -> Retrieved:
        t = time.perf_counter()
        order, facts, _ = self.rank(query)
        context, passages, kept = _fill(self.chunks, order, [], budget)
        return Retrieved(context, passages, kept, facts, time.perf_counter() - t)

    def graph_rr(self, query: str, budget: int = config.CONTEXT_TOKENS, k: int = 20, with_facts: bool = False) -> Retrieved:
        t = time.perf_counter()
        order, facts, dense = self.rank(query)
        fused: dict[int, float] = defaultdict(float)
        for ranking in (order[:k], [i for i, _ in dense[:k]]):
            for r, i in enumerate(ranking):
                fused[i] += 1.0 / (RRF_K + r + 1)
        cands = sorted(fused, key=lambda i: -fused[i])
        context, passages, kept = self._rerank_fill(query, cands, facts if with_facts else [], budget)
        return Retrieved(context, passages, kept, facts, time.perf_counter() - t)


_graph: HippoGraph | None = None


def graph(**kw) -> HippoGraph:
    global _graph
    if _graph is None:
        _graph = HippoGraph(**kw)
    return _graph
