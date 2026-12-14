"""
Graph-guided passage selection. The graph decides WHICH passages the model reads; the model reads full passages, not
relation lists. A short path (the relations walked from the question's entities) is kept for the answer's
explanation.

  1. SelfGraph (on HydraDB) finds the question's entities and walks one hop.
  2. Every chunk mentioning a walked entity scores weight / log(2 + chunks mentioning it): seeds count 1.0,
     neighbours 0.5, and entities that appear everywhere ("treatment") count for little.
  3. graph arm:  chunks by that score.  hybrid arm: reciprocal-rank fusion of the graph ranking and the vector ranking.
  4. Full chunks fill the shared budget, after a path of at most PATH_TOKENS of relation lines.
"""
from __future__ import annotations

import math
import time
from collections import defaultdict
from dataclasses import dataclass, field

from . import config
from .chunks import Chunk, load
from .tokens import count

PATH_TOKENS = 200
RRF_K = 60


@dataclass
class Retrieved:
    context: str
    passages: list[dict]
    graph_lines: list[str] = field(default_factory=list)
    seeds: list[str] = field(default_factory=list)
    latency_s: float = 0.0


class MentionIndex:
    """Which chunks mention an entity name (case-insensitive substring), cached per name."""

    def __init__(self, chunks: list[Chunk]) -> None:
        self.lower = [c.text.lower() for c in chunks]
        self._cache: dict[str, list[int]] = {}

    def chunks_for(self, name: str) -> list[int]:
        key = name.lower().strip()
        if len(key) < 3:
            return []
        if key not in self._cache:
            self._cache[key] = [i for i, t in enumerate(self.lower) if key in t]
        return self._cache[key]


def _fill(chunks: list[Chunk], order: list[int], path: list[str], budget: int) -> tuple[str, list[dict], list[str]]:
    lines, used, kept_path = [], 0, []
    for rel in path:
        cost = count(rel)
        if used + cost > PATH_TOKENS:
            break
        kept_path.append(rel)
        used += cost
    passages = []
    for i in order:
        cost = count(chunks[i].text)
        if used + cost > budget:
            if passages:
                break
            continue
        passages.append({"n": len(passages) + 1, "id": chunks[i].id, "text": chunks[i].text})
        used += cost
    for p in passages:
        lines.append(f"[{p['n']}] {p['text']}")
    if kept_path:
        lines.append("Graph path (relations between the question's entities):\n" + "\n".join(f"- {r}" for r in kept_path))
    return "\n\n".join(lines), passages, kept_path


class ExpandFromVector:
    """
    Vector first, graph second: the top vector chunks keep their places, and the graph adds what they connect to.
    Entities named in the top vector chunks seed a one-hop walk on HydraDB; chunks that mention the walked
    neighbours, and that vector search did not rank, take the last GRAPH_SLOTS places of the budget.
    """

    def __init__(self, seed_chunks: int = 2, graph_slots: int = 1) -> None:
        from .graph import GraphRetriever
        from .vector import VectorIndex

        self.chunks = load()
        self.pos = {c.id: i for i, c in enumerate(self.chunks)}
        self.mentions = MentionIndex(self.chunks)
        self.graph = GraphRetriever()
        self.vector = VectorIndex(self.chunks)
        self.seed_chunks, self.graph_slots = seed_chunks, graph_slots

    def retrieve(self, query: str, budget: int = config.CONTEXT_TOKENS) -> Retrieved:
        t = time.perf_counter()
        vec = [self.pos[c.id] for c, _ in self.vector.search(query, k=20)]
        top = vec[: self.seed_chunks]
        # seeds: graph entities named in the top vector chunks and in the question
        seed_query = query + "\n" + "\n".join(self.chunks[i].text[:1500] for i in top)
        seeds, entities, relations, _ = self.graph.walk(seed_query)
        seed_set = set(seeds)
        names = {e.id: e.name for e in entities}
        scores: dict[int, float] = defaultdict(float)
        for e in entities:
            if e.id in seed_set:
                continue  # the seeds' own chunks are what vector already found: reward where the hop leads
            hits = self.mentions.chunks_for(e.name)
            if hits:
                for i in hits:
                    scores[i] += 1.0 / math.log(2 + len(hits))
        in_vec = set(vec[:6])
        extra = [i for i in sorted(scores, key=lambda i: (-scores[i], i)) if i not in in_vec][: self.graph_slots]
        # vector order, with the graph's chunks placed before the vector tail that would not fit anyway
        keep = max(1, self._fits(vec, budget) - len(extra))
        order = vec[:keep] + extra + vec[keep:]
        path = [f"{names.get(r.from_entity, r.from_entity)} -[{r.type}]-> {names.get(r.to_entity, r.to_entity)}"
                for r in relations][:8]
        context, passages, kept = _fill(self.chunks, order, path, budget)
        return Retrieved(context, passages, kept, seeds, time.perf_counter() - t)

    def _fits(self, order: list[int], budget: int) -> int:
        used, n = PATH_TOKENS, 0
        for i in order:
            used += count(self.chunks[i].text)
            if used > budget:
                break
            n += 1
        return n


class GraphChunks:
    def __init__(self, fuse_with_vector: bool = False) -> None:
        from .graph import GraphRetriever

        self.chunks = load()
        self.pos = {c.id: i for i, c in enumerate(self.chunks)}
        self.mentions = MentionIndex(self.chunks)
        self.graph = GraphRetriever()
        self.vector = None
        if fuse_with_vector:
            from .vector import VectorIndex

            self.vector = VectorIndex(self.chunks)

    def graph_ranking(self, query: str) -> tuple[list[int], list[str], list[str]]:
        seeds, entities, relations, _ = self.graph.walk(query)
        seed_set = set(seeds)
        names = {e.id: e.name for e in entities}
        scores: dict[int, float] = defaultdict(float)
        for e in entities:
            hits = self.mentions.chunks_for(e.name)
            if not hits:
                continue
            w = (1.0 if e.id in seed_set else 0.5) / math.log(2 + len(hits))
            for i in hits:
                scores[i] += w
        order = sorted(scores, key=lambda i: (-scores[i], i))
        path = [f"{names.get(r.from_entity, r.from_entity)} -[{r.type}]-> {names.get(r.to_entity, r.to_entity)}"
                for r in relations if r.from_entity in seed_set or r.to_entity in seed_set]
        return order, path, seeds

    def retrieve(self, query: str, budget: int = config.CONTEXT_TOKENS) -> Retrieved:
        t = time.perf_counter()
        order, path, seeds = self.graph_ranking(query)
        if self.vector is not None:
            vec = [self.pos[c.id] for c, _ in self.vector.search(query, k=30)]
            fused: dict[int, float] = defaultdict(float)
            for ranking in (order[:30], vec):
                for rank, i in enumerate(ranking):
                    fused[i] += 1.0 / (RRF_K + rank + 1)
            order = sorted(fused, key=lambda i: (-fused[i], i))
        context, passages, kept = _fill(self.chunks, order, path, budget)
        return Retrieved(context, passages, kept, seeds, time.perf_counter() - t)
