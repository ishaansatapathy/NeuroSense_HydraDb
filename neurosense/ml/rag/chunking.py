"""
Markdown documents in knowledge/ -> retrieval chunks (docs/RAG_DESIGN.md, decision 4).

Chunks follow the document's own structure: split at headings, keep the heading path, cut long sections into
overlapping windows at sentence ends, and merge tiny sections into their neighbour so no chunk is a lone heading.
"""
from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass, field
from pathlib import Path

# Bump VERSION whenever chunking output changes: it is part of the index cache key.
VERSION = 2
MAX_WORDS = 350        # a section longer than this is cut into windows
WINDOW_WORDS = 250     # target window size
OVERLAP_WORDS = 50     # words repeated between consecutive windows
MIN_WORDS = 60         # a section shorter than this is merged with the next one under the same parent

HEADING = re.compile(r"^(#{1,6})\s+(.*\S)\s*$")
SENTENCE_END = re.compile(r"(?<=[.!?])\s+(?=[A-Z0-9\[(\"'])")


@dataclass
class Chunk:
    id: str
    doc_id: str
    title: str
    path: list[str]
    text: str
    url: str = ""
    licence: str = ""
    attribution: str = ""
    words: int = field(default=0)

    @property
    def embed_text(self) -> str:
        """What gets embedded: the heading path gives a short passage its context."""
        return f"{' > '.join([self.title, *self.path])}\n\n{self.text}"

    def to_dict(self) -> dict:
        return asdict(self)


def parse_front_matter(raw: str) -> tuple[dict, str]:
    """knowledge/ files start with `---`, one `key: <json>` per line, `---`."""
    if not raw.startswith("---"):
        return {}, raw
    end = raw.find("\n---", 3)
    if end < 0:
        return {}, raw
    meta: dict = {}
    for line in raw[3:end].strip().splitlines():
        key, sep, value = line.partition(":")
        if not sep:
            continue
        try:
            meta[key.strip()] = json.loads(value.strip())
        except json.JSONDecodeError:
            meta[key.strip()] = value.strip()
    return meta, raw[end + 4:].lstrip("\n")


def _sections(body: str, title: str) -> list[tuple[list[str], str]]:
    """(heading path, text) for every section, in order. A top heading that repeats the title is dropped."""
    stack: list[tuple[int, str]] = []
    out: list[tuple[list[str], list[str]]] = [([], [])]
    for line in body.splitlines():
        m = HEADING.match(line)
        if m:
            level, text = len(m.group(1)), m.group(2).strip()
            if level == 1 and text.lower() == title.lower():
                continue
            while stack and stack[-1][0] >= level:
                stack.pop()
            stack.append((level, text))
            path = [t for _, t in stack]
            # Papers from Europe PMC nest every section under "Abstract"; that parent is false for the body text.
            if len(path) > 1 and path[0].lower() == "abstract":
                path = path[1:]
            out.append((path, []))
        else:
            out[-1][1].append(line)
    sections = []
    for path, lines in out:
        text = "\n".join(lines).strip()
        text = re.sub(r"\n{3,}", "\n\n", text)
        if text:
            sections.append((path, text))
    return sections


def _sentences(text: str) -> list[str]:
    """Sentences; anything longer than half a window (a list, text without full stops) is cut by word count."""
    parts: list[str] = []
    for para in re.split(r"\n\s*\n", text):
        para = para.strip()
        if not para:
            continue
        for sent in SENTENCE_END.split(para):
            w = sent.split()
            for i in range(0, len(w), WINDOW_WORDS // 2):
                parts.append(" ".join(w[i:i + WINDOW_WORDS // 2]))
    return [p for p in parts if p]


def _windows(text: str) -> list[str]:
    """~WINDOW_WORDS-word windows cut at sentence ends, each starting OVERLAP_WORDS before the previous one ended."""
    sents = _sentences(text)
    sizes = [len(s.split()) for s in sents]
    windows, start = [], 0
    while start < len(sents):
        end, words = start, 0
        while end < len(sents) and (words < WINDOW_WORDS or end == start):
            words += sizes[end]
            end += 1
        windows.append(" ".join(sents[start:end]))
        if end >= len(sents):
            break
        back, overlap = end, 0  # step back whole sentences until about OVERLAP_WORDS are repeated
        while back - 1 > start and overlap < OVERLAP_WORDS:
            back -= 1
            overlap += sizes[back]
        start = back if back > start else end
    return windows


def chunk_document(raw: str, doc_id: str | None = None) -> list[Chunk]:
    meta, body = parse_front_matter(raw)
    doc_id = doc_id or str(meta.get("id") or "doc")
    title = str(meta.get("title") or doc_id)
    common = {"doc_id": doc_id, "title": title, "url": str(meta.get("source_url") or ""),
              "licence": str(meta.get("licence") or ""), "attribution": str(meta.get("attribution") or "")}

    # merge tiny sections forward while they share a parent
    merged: list[tuple[list[str], str]] = []
    pending: tuple[list[str], str] | None = None
    for path, text in _sections(body, title):
        if pending is not None:
            p_path, p_text = pending
            if p_path[:-1] == path[:-1] or p_path == path[:len(p_path)]:
                label = path[-1] if path else ""
                text = f"{p_text}\n\n{label}\n{text}".strip() if label else f"{p_text}\n\n{text}"
                path = p_path
            else:
                merged.append(pending)
            pending = None
        if len(text.split()) < MIN_WORDS:
            pending = (path, text)
        else:
            merged.append((path, text))
    if pending is not None:
        if merged and merged[-1][0][:-1] == pending[0][:-1]:
            merged[-1] = (merged[-1][0], f"{merged[-1][1]}\n\n{pending[1]}")
        else:
            merged.append(pending)

    chunks: list[Chunk] = []
    for path, text in merged:
        pieces = _windows(text) if len(text.split()) > MAX_WORDS else [text]
        for piece in pieces:
            chunks.append(Chunk(id=f"{doc_id}#{len(chunks)}", path=list(path), text=piece, words=len(piece.split()), **common))
    return chunks


def chunk_directory(kb_dir: Path) -> list[Chunk]:
    """Every stored document in knowledge/ (SOURCES.md and the manifest are not documents)."""
    chunks: list[Chunk] = []
    for path in sorted(kb_dir.glob("*.md")):
        if path.name == "SOURCES.md":
            continue
        chunks.extend(chunk_document(path.read_text(encoding="utf-8"), path.stem))
    return chunks
