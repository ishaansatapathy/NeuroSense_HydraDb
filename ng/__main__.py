"""
python -m ng <command>   (the Makefile calls these)

  data                 download the pinned benchmark files
  chunks               cut the shared chunks
  build-graph [--limit N]   extract the knowledge graph into HydraDB (LLM; resumable)
  retrieval [--arm A] [--limit N]   evidence recall per arm, no LLM
  answer --arm A [--limit N]        answers + cost/latency per arm (LLM, cached)
"""
from __future__ import annotations

import argparse
import asyncio
import json

from . import chunks, data, retrieval_eval

ARMS = ("oracle", "vector", "vector_sent", "factgraph", "factgraph_nofacts", "fusion", "fusion_rrf", "fusion_facts", "vector_rr", "hippo", "graph_rr", "graph_rr_facts", "ppr", "graph",
        "hybrid", "expand", "selfgraph")


def retriever(arm: str):
    if arm in ("factgraph", "factgraph_nofacts", "fusion", "fusion_rrf", "fusion_facts", "fusion", "fusion_rrf", "fusion_facts", "precise", "vector_sent_rr", "vector_sent"):   # sentence-level graph retrieval and its dense control, ng/factgraph.py
        import os

        from . import factgraph

        # tuning knobs for the dev split only (FG_UW=0.2 FG_WINDOW=1 ...); the defaults are what test runs use
        kw = {k: float(os.environ[e]) for k, e in (("unit_weight", "FG_UW"), ("damping", "FG_DAMP")) if e in os.environ}
        kw.update({k: int(os.environ[e]) for k, e in (("window", "FG_WINDOW"), ("top_triples", "FG_KT"),
                                                      ("dense_top", "FG_DTOP")) if e in os.environ})
        g = factgraph.graph(**kw)
        if arm == "factgraph_nofacts":
            return lambda q, **kw: g.factgraph(q, with_facts=False, **kw)
        if arm == "fusion":
            return g.fusion
        if arm == "fusion_rrf":
            return lambda q, **kw: g.fusion(q, mode="rrf", **kw)
        if arm == "precise":
            return g.precise
        if arm == "vector_sent_rr":
            return lambda q, **kw: g.precise(q, graph=False, **kw)
        if arm == "fusion_facts":
            return lambda q, **kw: g.fusion(q, with_facts=True, **kw)
        return getattr(g, arm)
    if arm == "oracle":       # NOT a system: the gold evidence as context, to measure the ceiling of model + judge
        from .vector import Retrieved

        gold = {q.question: q.evidence for q in data.questions()}

        def oracle(q: str):
            ev = gold.get(q) or []
            passages = [{"n": i, "id": "gold", "text": e} for i, e in enumerate(ev, 1)]
            return Retrieved("\n\n".join(f"[{p['n']}] {p['text']}" for p in passages), passages, 0.0)

        return oracle
    if arm == "vector":
        from .vector import VectorIndex

        return VectorIndex().retrieve
    if arm in ("vector_rr", "hippo", "graph_rr", "graph_rr_facts"):   # see ng/hipporag.py
        from . import hipporag

        g = hipporag.graph()
        if arm == "graph_rr_facts":
            return lambda q: g.graph_rr(q, with_facts=True)
        return getattr(g, arm)
    if arm == "ppr":          # HippoRAG-2-style personalised PageRank over the SelfGraph/HydraDB graph
        from .ppr import PPRRetriever

        return PPRRetriever().retrieve
    if arm == "graph":        # the graph chooses the passages
        from .graphchunks import GraphChunks

        return GraphChunks().retrieve
    if arm == "hybrid":       # graph ranking fused with vector ranking
        from .graphchunks import GraphChunks

        return GraphChunks(fuse_with_vector=True).retrieve
    if arm == "expand":       # vector first; the graph hops from its top chunks to connected passages
        from .graphchunks import ExpandFromVector

        return ExpandFromVector().retrieve
    if arm == "selfgraph":    # SelfGraph's own context as it comes (passages + relation lines), for reference
        from .graph import GraphRetriever

        return GraphRetriever().retrieve
    raise SystemExit(f"unknown arm {arm!r}; choose from {ARMS}")


def main() -> None:
    p = argparse.ArgumentParser(prog="ng")
    p.add_argument("command", choices=["data", "chunks", "build-graph", "retrieval", "answer"])
    p.add_argument("--arm", help="one arm, or several joined by commas: " + ", ".join(ARMS))
    p.add_argument("--limit", type=int)
    p.add_argument("--split", choices=["all", "dev", "test"], default="all")
    a = p.parse_args()

    if a.command == "data":
        data.download()
    elif a.command == "chunks":
        chunks.build()
    elif a.command == "build-graph":
        from .graph import build

        print(json.dumps(asyncio.run(build(a.limit)), indent=2))
    elif a.command == "retrieval":
        for arm in a.arm.split(",") if a.arm else ARMS:
            retrieval_eval.show(retrieval_eval.run(arm, retriever(arm), a.limit, a.split))
    elif a.command == "answer":
        if not a.arm:
            raise SystemExit("--arm is required")
        from .run import run

        print(json.dumps(run(a.arm, retriever(a.arm), a.limit, a.split), indent=2))


if __name__ == "__main__":
    main()
