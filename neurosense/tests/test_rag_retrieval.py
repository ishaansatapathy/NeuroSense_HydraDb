"""RAG chunking and hybrid retrieval (plan tasks 19 to 21). A hashing embedder stands in for the real model."""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

import numpy as np
import pytest

from ml.rag import chunking
from ml.rag.chunking import chunk_directory, chunk_document, parse_front_matter
from ml.rag.index import BM25, RagIndex, tokenize

ROOT = Path(__file__).resolve().parents[1]


class HashEmbedder:
    """Bag-of-words hashed into 256 dims: similar wording -> similar vectors. Counts passage encodes."""

    def __init__(self, name: str = "hash-test"):
        self.name = name
        self.passage_calls = 0

    def encode(self, texts, kind):
        if kind == "passage":
            self.passage_calls += 1
        out = np.zeros((len(texts), 256), dtype=np.float32)
        for i, t in enumerate(texts):
            for tok in tokenize(t):
                out[i, int(hashlib.md5(tok.encode()).hexdigest(), 16) % 256] += 1
        norms = np.linalg.norm(out, axis=1, keepdims=True)
        return out / np.where(norms == 0, 1, norms)


def doc(body: str, **meta) -> str:
    meta = {"id": "d1", "title": "Test Doc", "source_url": "https://example.org/d1", "licence": "CC BY",
            "attribution": "Source: Example.", **meta}
    return "---\n" + "\n".join(f"{k}: {json.dumps(v)}" for k, v in meta.items()) + "\n---\n\n" + body


def words(n: int, word: str = "word") -> str:
    """n words in sentences of ten."""
    return " ".join(f"{word}{i}." if i % 10 == 9 else f"{word}{i}" for i in range(n))


# ---- chunking ------------------------------------------------------------------------------------------
def test_front_matter_is_parsed():
    meta, body = parse_front_matter(doc("Hello"))
    assert meta["id"] == "d1" and meta["licence"] == "CC BY" and body.strip() == "Hello"
    assert parse_front_matter("no front matter") == ({}, "no front matter")


def test_headings_become_paths_and_the_title_heading_is_dropped():
    body = f"# Test Doc\n\n## Methods\n\n{words(80)}\n\n### Arm\n\n{words(80, 'arm')}\n\n## Results\n\n{words(80, 'res')}"
    ch = chunk_document(doc(body))
    assert [c.path for c in ch] == [["Methods"], ["Methods", "Arm"], ["Results"]]
    assert ch[0].embed_text.startswith("Test Doc > Methods\n\n")
    assert all(c.url == "https://example.org/d1" and c.attribution == "Source: Example." for c in ch)


def test_long_sections_become_overlapping_windows_that_cover_everything():
    text = words(900)
    ch = chunk_document(doc(f"## Long\n\n{text}"))
    assert len(ch) >= 3
    assert all(c.words <= chunking.WINDOW_WORDS + 20 for c in ch)
    for a, b in zip(ch, ch[1:]):
        assert set(a.text.split()) & set(b.text.split())  # consecutive windows overlap
    covered = set(" ".join(c.text for c in ch).split())
    assert covered == set(text.split())


def test_tiny_sections_are_merged_not_dropped():
    body = f"## Part\n\n### A\n\nShort one.\n\n### B\n\n{words(80, 'bee')}"
    ch = chunk_document(doc(body))
    assert len(ch) == 1 and "Short one." in ch[0].text and "B" in ch[0].text


def test_chunk_ids_are_unique_and_stable():
    body = f"## X\n\n{words(700)}\n\n## Y\n\n{words(100, 'y')}"
    a, b = chunk_document(doc(body)), chunk_document(doc(body))
    assert [c.id for c in a] == [c.id for c in b] == [f"d1#{i}" for i in range(len(a))]


def test_the_real_knowledge_base_chunks_sensibly():
    ch = chunk_directory(ROOT / "knowledge")
    stored = {p.stem for p in (ROOT / "knowledge").glob("*.md")} - {"SOURCES"}
    assert {c.doc_id for c in ch} == stored                      # every stored document, nothing else
    assert not any(c.doc_id.startswith("ninds") for c in ch)     # link-only sources are never indexed
    assert 100 <= len(ch) <= 400
    assert all(20 <= c.words <= chunking.MAX_WORDS for c in ch)
    assert len({c.id for c in ch}) == len(ch)
    assert all(c.url and c.licence for c in ch if not c.doc_id.startswith("rehabtwin"))


# ---- BM25 ------------------------------------------------------------------------------------------------
def test_bm25_prefers_documents_with_the_rare_term():
    docs = [tokenize(t) for t in ("mirror therapy for the hand", "walking practice daily", "hand hand hand practice")]
    s = BM25(docs).scores(tokenize("mirror therapy"))
    assert s.argmax() == 0 and s[1] == 0
    assert not BM25(docs).scores(tokenize("zebra")).any()


def test_tokenizer_keeps_clinical_terms_and_other_scripts():
    assert tokenize("The CIMT and Fugl-Meyer score") == ["cimt", "fugl", "meyer", "score"]
    assert tokenize("हाथ की कसरत") != []


# ---- hybrid index ------------------------------------------------------------------------------------------
@pytest.fixture()
def kb(tmp_path):
    d = tmp_path / "knowledge"
    d.mkdir()
    (d / "hand.md").write_text(doc(f"## Hand\n\nMirror therapy uses a mirror to train the weak hand. {words(70)}", id="hand"), encoding="utf-8")
    (d / "walk.md").write_text(doc(f"## Walking\n\nTreadmill walking practice improves gait speed. {words(70, 'w')}", id="walk"), encoding="utf-8")
    (d / "cimt.md").write_text(doc(f"## CIMT\n\nConstraint-induced movement therapy (CIMT) restrains the strong arm. {words(70, 'c')}", id="cimt"), encoding="utf-8")
    (d / "SOURCES.md").write_text("# not a document, mirror mirror mirror", encoding="utf-8")
    return d


def test_search_finds_the_right_document(kb):
    idx = RagIndex.build(kb, HashEmbedder())
    assert idx.search("mirror therapy for my hand", k=1)[0].chunk.doc_id == "hand"
    assert idx.search("what is CIMT", k=1)[0].chunk.doc_id == "cimt"
    hits = idx.search("treadmill gait", k=3)
    assert hits[0].chunk.doc_id == "walk" and hits[0].keyword_rank == 0
    assert [h.score for h in hits] == sorted((h.score for h in hits), reverse=True)
    assert idx.search("   ") == []
    assert all(h.chunk.doc_id != "SOURCES" for h in idx.search("mirror", k=5))


def test_cache_is_reused_only_for_the_same_corpus_and_model(kb, tmp_path):
    cache = tmp_path / "cache"
    e = HashEmbedder()
    RagIndex.load_or_build(kb, cache, e)
    RagIndex.load_or_build(kb, cache, e)
    assert e.passage_calls == 1                                   # second start reused the cache
    (kb / "walk.md").write_text(doc(f"## Walking\n\nNew text about stairs. {words(70)}", id="walk"), encoding="utf-8")
    idx = RagIndex.load_or_build(kb, cache, e)
    assert e.passage_calls == 2 and any("stairs" in c.text for c in idx.chunks)   # edited corpus -> rebuilt
    other = HashEmbedder("another-model")
    RagIndex.load_or_build(kb, cache, other)
    assert other.passage_calls == 1                               # different model -> rebuilt


def test_a_corrupt_cache_is_rebuilt(kb, tmp_path):
    cache = tmp_path / "cache"
    e = HashEmbedder()
    RagIndex.load_or_build(kb, cache, e)
    (cache / "chunks.json").write_text("{not json", encoding="utf-8")
    idx = RagIndex.load_or_build(kb, cache, e)
    assert e.passage_calls == 2 and len(idx.chunks) == 3


def test_vectors_and_chunks_must_match():
    with pytest.raises(ValueError):
        RagIndex([], np.zeros((1, 4), dtype=np.float32), HashEmbedder())


def test_e5_and_bge_get_their_prefixes():
    from ml.rag.index import SentenceEmbedder

    e5, bge, other = SentenceEmbedder("intfloat/multilingual-e5-small"), SentenceEmbedder("BAAI/bge-small-en-v1.5"), SentenceEmbedder("x/y")
    assert (e5.query_prefix, e5.passage_prefix) == ("query: ", "passage: ")
    assert bge.query_prefix.startswith("Represent") and bge.passage_prefix == ""
    assert (other.query_prefix, other.passage_prefix) == ("", "")
    assert e5._model is None  # nothing is downloaded until the first encode


def test_no_chunk_text_is_lost_on_the_real_corpus():
    """Every sentence of every stored document ends up in at least one chunk."""
    ch = chunk_directory(ROOT / "knowledge")
    by_doc: dict[str, str] = {}
    for c in ch:
        by_doc[c.doc_id] = by_doc.get(c.doc_id, "") + " " + c.text
    for p in (ROOT / "knowledge").glob("*.md"):
        if p.name == "SOURCES.md":
            continue
        _meta, body = parse_front_matter(p.read_text(encoding="utf-8"))
        body_words = set(re.findall(r"\w+", re.sub(r"^#{1,6} .*$", "", body, flags=re.M)))
        chunk_words = set(re.findall(r"\w+", by_doc[p.stem]))
        assert body_words <= chunk_words, f"{p.stem}: {sorted(body_words - chunk_words)[:5]}"


def test_a_false_abstract_parent_is_dropped():
    body = f"## Abstract\n\n{words(70, 'abs')}\n\n### 1. Introduction\n\n{words(80, 'intro')}"
    assert [c.path for c in chunk_document(doc(body))] == [["Abstract"], ["1. Introduction"]]


def test_changing_the_chunking_rules_invalidates_the_cache(kb, tmp_path, monkeypatch):
    cache = tmp_path / "cache"
    e = HashEmbedder()
    RagIndex.load_or_build(kb, cache, e)
    monkeypatch.setattr(chunking, "VERSION", chunking.VERSION + 1)
    RagIndex.load_or_build(kb, cache, e)
    assert e.passage_calls == 2
