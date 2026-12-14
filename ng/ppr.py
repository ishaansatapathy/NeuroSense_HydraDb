"""
HippoRAG-2-style retrieval over the graph SelfGraph built in HydraDB.

HydraDB is the system of record: SelfGraph extracted the entities, relations and their provenance into it. Querying it
per question costs ~16 s (seeding scans every entity over Bolt), so retrieval runs on an in-memory projection of the
same graph, exported once with SelfGraph's export_snapshot() and refreshed after every `make graph`.

Graph: entity nodes (one per SelfGraph entity) and passage nodes (one per chunk). Edges: every current relation
(entity - entity) and every provenance link (entity - passage the entity or its relation was extracted from).

Query: reset probability on the entities whose names are closest to the question (embedding similarity) and, with a
small weight, on the passages dense retrieval ranks highest; personalised PageRank spreads it along the graph; passages
are ranked by the mass they end with. A passage reached through the entities of the question and of the other
relevant passages ranks high even if it shares few words with the question: the multi-hop case.
"""
from __future__ import annotations

import json
import time
from collections import defaultdict
from dataclasses import dataclass, field

import numpy as np
import scipy.sparse as sp

from . import config
from .chunks import load
from .graphchunks import _fill
from .vector import QUERY_PREFIX, VectorIndex, embedder

SNAPSHOT = config.DATA / "snapshot.json"


@dataclass
class Retrieved:
    context: str
    passages: list[dict]
    graph_lines: list[str] = field(default_factory=list)
    seeds: list[str] = field(default_factory=list)
    latency_s: float = 0.0


def export_snapshot() -> None:
    """One-off: copy the graph out of HydraDB (about 12 minutes for ~42k rows)."""
    import asyncio

    from .graph import open_graph

    async def run():
        async with open_graph(with_llm=False) as g:
            return await g.export_snapshot()

    rows = asyncio.run(run())
    SNAPSHOT.write_text(json.dumps(rows, default=str), encoding="utf-8")
    print(f"[snapshot] {len(rows)} rows -> {SNAPSHOT}")


class PPRRetriever:
    def __init__(self, damping: float = 0.5, seed_entities: int = 10, passage_weight: float = 0.05,
                 dense_passages: int = 20) -> None:
        self.damping, self.k_ent, self.pw, self.k_pas = damping, seed_entities, passage_weight, dense_passages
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
                and (r["props"].get("is_current", True))]
        rel_ends = {r["props"]["id"]: (r["from_id"], r["to_id"], r["type"]) for r in rels}
        edges: dict[tuple[int, int], float] = defaultdict(float)
        for a, b, _t in rel_ends.values():
            if a in eidx and b in eidx and a != b:
                edges[(eidx[a], eidx[b])] += 1.0
        # provenance: Evidence(target = entity or relation, source_id = our chunk id)
        self.ent_chunks: dict[int, set[int]] = defaultdict(set)
        for r in rows:
            if r["kind"] == "node" and r.get("label") == "Evidence":
                p = r["props"]
                c = self.pos.get(p.get("source_id"))
                if c is None:
                    continue
                targets = [p["target_id"]] if p.get("target_id") in eidx else list(rel_ends.get(p.get("target_id"), ())[:2])
                for t in targets:
                    if t in eidx:
                        self.ent_chunks[eidx[t]].add(c)
        for e, cs in self.ent_chunks.items():
            for c in cs:
                edges[(e, n_e + c)] += 1.0
        self.rel_by_ent: dict[int, list[tuple[str, str, str]]] = defaultdict(list)
        for a, b, t in rel_ends.values():
            if a in eidx and b in eidx:
                item = (self.ent_names[eidx[a]], t, self.ent_names[eidx[b]])
                self.rel_by_ent[eidx[a]].append(item)
                self.rel_by_ent[eidx[b]].append(item)

        n = n_e + n_p
        ii, jj, ww = [], [], []
        for (a, b), w in edges.items():  # undirected: extracted relations point either way
            ii += [a, b]; jj += [b, a]; ww += [w, w]
        adj = sp.csr_matrix((ww, (ii, jj)), shape=(n, n))
        deg = np.asarray(adj.sum(axis=1)).ravel()
        deg[deg == 0] = 1.0
        self.P = sp.diags(1.0 / deg) @ adj  # row-stochastic transition matrix
        cache = config.CACHE / f"ent_emb_{len(self.ent_names)}.npy"
        if cache.exists():
            self.ent_vecs = np.load(cache)
        else:
            self.ent_vecs = embedder().encode(self.ent_names, batch_size=64, normalize_embeddings=True,
                                              show_progress_bar=False).astype("float32")
            np.save(cache, self.ent_vecs)
        print(f"[ppr] {n_e} entities, {n_p} passages, {len(edges)} edges", flush=True)

    def _ppr(self, reset: np.ndarray, iters: int = 30) -> np.ndarray:
        reset = reset / reset.sum()
        x = reset.copy()
        PT = self.P.T.tocsr()
        for _ in range(iters):
            x = (1 - self.damping) * reset + self.damping * (PT @ x)
        return x

    def retrieve(self, query: str, budget: int = config.CONTEXT_TOKENS) -> Retrieved:
        t = time.perf_counter()
        q = embedder().encode([QUERY_PREFIX + query], normalize_embeddings=True).astype("float32")[0]
        sims = self.ent_vecs @ q
        top_e = np.argsort(-sims)[: self.k_ent]
        reset = np.zeros(self.P.shape[0], dtype="float64")
        for e in top_e:
            reset[e] = max(float(sims[e]), 0.0)
        dense = self.vector.search(query, k=self.k_pas)
        for chunk, score in dense:
            reset[self.n_e + self.pos[chunk.id]] += self.pw * max(score, 0.0)
        scores = self._ppr(reset)
        passage_scores = scores[self.n_e:]
        order = list(np.argsort(-passage_scores))
        path = []
        for e in top_e[:4]:
            path += [f"{a} -[{t}]-> {b}" for a, t, b in self.rel_by_ent.get(int(e), [])[:2]]
        context, passages, kept = _fill(self.chunks, order, path, budget)
        return Retrieved(context, passages, kept, [self.ent_ids[e] for e in top_e], time.perf_counter() - t)
