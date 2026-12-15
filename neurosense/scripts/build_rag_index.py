"""
Build (or refresh) the RAG search index from knowledge/ into data/rag/, and try a few searches.

    python scripts/build_rag_index.py                                  # default model
    python scripts/build_rag_index.py --model BAAI/bge-small-en-v1.5   # compare another model
    python scripts/build_rag_index.py --query "how often should I practise hand exercises"

The server builds the same index on first use if it is missing or stale, so this script is optional; it is handy
after editing knowledge/ and for checking what retrieval returns.
"""
from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from ml.rag.index import DEFAULT_MODEL, RagIndex, SentenceEmbedder  # noqa: E402

KB_DIR = ROOT / "knowledge"
CACHE_DIR = ROOT / "data" / "rag"

SAMPLE_QUERIES = [
    "How often should I practise hand exercises?",
    "What is constraint-induced movement therapy?",
    "हाथ की कसरत कितनी बार करनी चाहिए?",  # Hindi: how often should I do hand exercises?
]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--model", default=DEFAULT_MODEL)
    ap.add_argument("--query", action="append", help="try a search (repeatable); defaults to a few samples")
    ap.add_argument("-k", type=int, default=5)
    args = ap.parse_args(argv)

    cache = CACHE_DIR if args.model == DEFAULT_MODEL else CACHE_DIR / args.model.replace("/", "__")
    t = time.perf_counter()
    index = RagIndex.load_or_build(KB_DIR, cache, SentenceEmbedder(args.model))
    print(f"index ready in {time.perf_counter() - t:.1f}s: {index.stats()}  ({cache.relative_to(ROOT)})")
    for q in args.query or SAMPLE_QUERIES:
        t = time.perf_counter()
        hits = index.search(q, k=args.k)
        print(f"\n> {q}   ({(time.perf_counter() - t) * 1000:.0f} ms)")
        for h in hits:
            where = " > ".join(h.chunk.path)[:60]
            print(f"  {h.score:.4f}  cos {h.dense:.3f}  bm25 {h.keyword:5.1f}  {h.chunk.id:32s} {where}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
