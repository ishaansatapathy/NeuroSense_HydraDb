"""
The graph arm: SelfGraph extracts a typed medical knowledge graph from the shared chunks (one source per chunk, so
every passage traces back to a chunk id) and stores it in HydraDB. Retrieval seeds entities from the question,
walks the graph, and returns numbered source passages plus the relation lines it walked: the answer's path.
"""
from __future__ import annotations

import asyncio
import json
import time
from dataclasses import dataclass

from selfgraph import HydraDBStore, LLMConfig, Schema, SelfGraph

from . import config
from .chunks import load

ENTITY_TYPES = [
    {"name": "Condition", "aliases": ["disease", "cancer", "tumor", "disorder"]},
    {"name": "Treatment", "aliases": ["therapy", "regimen"]},
    {"name": "Drug", "aliases": ["medication", "medicine", "chemotherapy agent"]},
    {"name": "Procedure", "aliases": ["surgery", "operation"]},
    {"name": "Test", "aliases": ["diagnostic test", "imaging", "biopsy", "scan", "exam"]},
    {"name": "Symptom", "aliases": ["sign"]},
    {"name": "SideEffect", "aliases": ["adverse effect", "complication"]},
    {"name": "RiskFactor"},
    {"name": "Stage", "aliases": ["grade", "phase"]},
    {"name": "BodyPart", "aliases": ["organ", "anatomy", "location"]},
    {"name": "Biomarker", "aliases": ["gene", "mutation", "marker"]},
    {"name": "CareTeam", "aliases": ["specialist", "doctor role"]},
]
RELATION_TYPES = [
    "TREATS", "USED_FOR", "DIAGNOSES", "CAUSES", "HAS_SYMPTOM", "HAS_SIDE_EFFECT", "RISK_FACTOR_FOR", "HAS_STAGE",
    "LOCATED_IN", "SPREADS_TO", "RECOMMENDED_FOR", "NOT_RECOMMENDED_FOR", "FOLLOWED_BY", "PART_OF", "TYPE_OF",
    "PREVENTS", "MONITORS", "INCREASES", "DECREASES", "RELATED_TO",
]


def schema() -> Schema:
    return Schema(entities=ENTITY_TYPES, relations=[{"type": t} for t in RELATION_TYPES])


def store() -> HydraDBStore:
    token = config.HYDRA_TOKEN_FILE.read_text(encoding="utf-8").strip()
    return HydraDBStore(config.HYDRA_URI, auth=("neurograph", token))


def llm(concurrency: int = 8) -> LLMConfig:
    return LLMConfig(provider="openai", model=config.LLM_MODEL, api_key=config.openai_key(), concurrency=concurrency)


NAMESPACE = "graphrag_bench_medical"

# Only entities and relations: SelfGraph's preference and decision passes are for agent memory, not guidelines.
LLM_TASKS = {"preferences": {"enabled": False}, "decisions": {"enabled": False}}

INSTRUCTIONS = {
    "entities": (
        "The text is a cancer patient guideline. Extract medical entities with one of the declared types. Use the "
        "most specific short name (at most five words), e.g. 'Mohs surgery', 'basal cell carcinoma', 'PD-L1'. Do not "
        "extract generic words such as 'treatment', 'cancer', 'doctor' or 'patient' on their own."
    ),
    "relations": (
        "Extract relations between the extracted entities using the declared relation types. Prefer a specific type "
        "(TREATS, DIAGNOSES, HAS_SIDE_EFFECT, RISK_FACTOR_FOR, FOLLOWED_BY, NOT_RECOMMENDED_FOR, ...) over RELATED_TO."
    ),
}


def open_graph(with_llm: bool = True) -> SelfGraph:
    # resolver="exact": fuzzy and alias merging joined different procedures (shave excision into curettage and
    # electrodesiccation) in testing; in a medical graph a wrong merge is worse than a duplicate.
    return SelfGraph(store(), llm=llm() if with_llm else None, llm_tasks=LLM_TASKS, instructions=INSTRUCTIONS,
                     schema=schema(), resolver="exact", namespace=NAMESPACE)


async def build(limit: int | None = None, parallel: int = 6) -> dict:
    """Insert every chunk as its own source. Resumable: chunks already stored are skipped."""
    chunks = load()[:limit] if limit else load()
    done_path = config.RUNS / "graph_build_done.json"
    done = set(json.loads(done_path.read_text())) if done_path.exists() else set()
    t0 = time.perf_counter()
    stats = {"entities": 0, "relations": 0, "warnings": 0, "failed": []}
    todo = [c for c in chunks if c.id not in done]
    gate = asyncio.Semaphore(parallel)  # LLM extraction runs in parallel; HydraDB serialises the writes itself
    done_path.parent.mkdir(parents=True, exist_ok=True)

    async def one(g, c):
        async with gate:
            try:
                res = await g.insert.text(c.text, source_id=c.id)
            except Exception as e:  # one bad chunk must not stop a 70-minute build; it is listed and retried next run
                stats["failed"].append(f"{c.id}: {type(e).__name__}: {str(e)[:120]}")
                return
            stats["entities"] += len(res.entities or [])
            stats["relations"] += len(res.relations or [])
            stats["warnings"] += len(res.warnings or [])
            done.add(c.id)
            if len(done) % 10 == 0:
                done_path.write_text(json.dumps(sorted(done)))
                print(f"[graph] {len(done)}/{len(chunks)} chunks, {time.perf_counter() - t0:.0f}s", flush=True)

    async with open_graph() as g:
        await asyncio.gather(*(one(g, c) for c in todo))
    done_path.write_text(json.dumps(sorted(done)))
    out = {"chunks_done": len(done), "chunks_total": len(chunks), "seconds": round(time.perf_counter() - t0, 1), **stats}
    (config.RUNS / "graph_build_stats.json").write_text(json.dumps(out, indent=2))
    return out


@dataclass
class Retrieved:
    context: str
    passages: list[dict]
    graph_lines: list[str]
    seeds: list[str]
    latency_s: float


class GraphRetriever:
    """Holds one open SelfGraph for many queries (no LLM needed at query time)."""

    # Seeds come from SelfGraph's entity search (0.1 s on HydraDB) and are passed to a one-hop walk (about 0.6 s).
    # Letting retrieve() seed by itself scans every entity over Bolt (about 13 s of 16 s per query in profiling),
    # and depth 2 triggers the same scan again: same seeds, 20x slower. See scratch/probe_seeded.py.
    def __init__(self, strategy: str = "bfs", depth: int = 1, seeds: int = 10) -> None:
        self.strategy, self.depth, self.k = strategy, depth, seeds
        self._loop = asyncio.new_event_loop()
        self._g = open_graph(with_llm=False)
        self._loop.run_until_complete(self._g.__aenter__())

    def retrieve(self, query: str, budget: int = config.CONTEXT_TOKENS) -> Retrieved:
        t = time.perf_counter()
        r = self._loop.run_until_complete(self._retrieve(query, budget))
        ev = [e if isinstance(e, dict) else e.model_dump() for e in (r.evidence or [])]
        passages = [e for e in ev if e.get("kind") == "passage"]
        lines = [e["text"] for e in ev if e.get("kind") == "relation"]
        seeds = [getattr(s, "id", str(s)) for s in (r.seeds or [])]
        return Retrieved(r.context, passages, lines, seeds, time.perf_counter() - t)

    def walk(self, query: str):
        """Seeds and their one-hop neighbourhood: (seed ids, subgraph entities, subgraph relations, numbered result)."""
        r = self._loop.run_until_complete(self._retrieve(query, config.CONTEXT_TOKENS))
        seeds = [getattr(s, "id", str(s)) for s in (r.seeds or [])]
        sg = r.subgraph
        return seeds, (sg.entities if sg else []), (sg.relations if sg else []), r

    async def _retrieve(self, query: str, budget: int):
        hits = await self._g.search(query, k=self.k, kinds=["entity"])
        ids = [h.id for h in hits.hits]
        if not ids:  # nothing in the graph matches: let SelfGraph try its full seeding once
            return await self._g.retrieve(query, strategy=self.strategy, depth=self.depth, budget_tokens=budget,
                                          numbered=True)
        return await self._g.retrieve(entity_ids=ids, strategy=self.strategy, depth=self.depth, budget_tokens=budget,
                                      numbered=True)

    def close(self) -> None:
        self._loop.run_until_complete(self._g.__aexit__(None, None, None))
        self._loop.close()
