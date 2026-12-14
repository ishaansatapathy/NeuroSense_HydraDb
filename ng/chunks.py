"""One chunking for every arm: SelfGraph's own chunker, cut once and saved, so no arm sees different text."""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass

from selfgraph.extraction.chunking import chunk_text

from . import config, data


@dataclass(frozen=True)
class Chunk:
    id: str
    text: str


def build() -> list[Chunk]:
    pieces = chunk_text(data.corpus_text(), max_tokens=config.CHUNK_TOKENS, overlap_tokens=config.CHUNK_OVERLAP)
    chunks = [Chunk(f"c{i:05d}", getattr(p, "text", str(p))) for i, p in enumerate(pieces)]
    path = config.DATA / "chunks.json"
    path.write_text(json.dumps([asdict(c) for c in chunks], ensure_ascii=False), encoding="utf-8")
    print(f"[chunks] {len(chunks)} chunks of <= {config.CHUNK_TOKENS} tokens -> {path.name}")
    return chunks


def load() -> list[Chunk]:
    path = config.DATA / "chunks.json"
    if not path.exists():
        return build()
    return [Chunk(**c) for c in json.loads(path.read_text(encoding="utf-8"))]
