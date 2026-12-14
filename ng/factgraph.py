"""
Sentence-level graph retrieval: the graph picks WHICH SENTENCES the model reads, from anywhere in the corpus.

Why: every arm gets the same 2,000-token budget. Whole 512-token chunks fill it with about four passages, and on the
dev split 30% of vector answers were "the context does not say" (they score 0.31 against 0.74 for the rest). The
graph knows which sentences mention which entities, so it can spend the same budget on 20-40 sentences about the
question's entities drawn from many chunks, instead of four chunks that are only partly relevant.

The graph (all from the SelfGraph extraction in HydraDB, plus the shared chunks):
  entity  --mentioned in-->  sentence      (entity name or alias appears in the sentence, whole words)
  entity  --relation------>  entity        (SelfGraph's extracted relations)
  entity  --synonym------->  entity        (names that embed close together, as in HippoRAG 2)
  sentence --next--------->  sentence      (neighbours in the same chunk, so a hit pulls its lead-in)

Personalised PageRank seeds (HippoRAG 2 recipe, lifted from passages to sentences):
  * query-to-triple similarity: the top relations' endpoints
  * entities named in the question itself
  * a small reset weight on each sentence from its dense similarity to the question

Arms:
  factgraph    PPR over the graph above              -> sentences grouped by source chunk -> shared budget
  vector_sent  the same sentences ranked by dense similarity alone, same grouping and budget (the control: if
               factgraph beats it, the gain comes from the graph, not from cutting text into sentences)
"""
from __future__ import annotations

import hashlib
import json
import re
import time
from collections import defaultdict
from dataclasses import dataclass

import numpy as np
import scipy.sparse as sp

from . import config
from .chunks import load
from .ppr import SNAPSHOT
from .tokens import count
from .vector import QUERY_PREFIX, embedder

SYN_THRESHOLD = 0.88
MAX_NGRAM = 6
HUB_LIMIT = 400          # an entity named in more sentences than this ("cancer", "treatment") gets no mention edges
_WORD = re.compile(r"[a-z0-9]+")
_SPLIT = re.compile(r"(?<=[.!?])\s+(?=[A-Z0-9(\"'])")


@dataclass
class Retrieved:
    context: str
    passages: list[dict]
    facts: list[str]
    latency_s: float


@dataclass(frozen=True)
class Unit:
    id: int
    chunk: str
    pos: int          # index inside its chunk, to keep reading order
    text: str


def _norm(text: str) -> str:
    return " ".join(_WORD.findall(text.lower()))


def split_units(chunks, whole_doc_tokens: int = 0) -> list[Unit]:
    """Sentences, with fragments under 8 words joined to the next (flattened headings), deduplicated across the
    64-token chunk overlaps. A text of at most `whole_doc_tokens` tokens stays one unit: a short card ("Exercise X.
    Dose: ... Supported by ...") is already fact-sized, and cut into sentences its dose or study loses the name it
    belongs to (the stroke check lost to vector RAG that way). Off (0) for the benchmark's 512-token chunks."""
    units, seen = [], set()
    for c in chunks:
        if whole_doc_tokens and count(c.text) <= whole_doc_tokens:
            key = _norm(c.text)
            if key and key not in seen:
                seen.add(key)
                units.append(Unit(len(units), c.id, 0, c.text.strip()))
            continue
        parts = [p.strip() for p in _SPLIT.split(c.text) if p.strip()]
        merged, buf = [], ""
        for p in parts:
            buf = f"{buf} {p}".strip()
            if len(buf.split()) >= 8:
                merged.append(buf)
                buf = ""
        if buf:
            if merged:
                merged[-1] += " " + buf
            else:
                merged.append(buf)
        for i, s in enumerate(merged):
            key = _norm(s)
            if key in seen:
                continue
            seen.add(key)
            units.append(Unit(len(units), c.id, i, s))
    return units


def _ngrams(words: list[str]):
    for n in range(1, MAX_NGRAM + 1):
        for i in range(len(words) - n + 1):
            yield " ".join(words[i:i + n])


@dataclass(frozen=True)
class Doc:
    id: str
    text: str


@dataclass
class Corpus:
    """What the engine is built from: texts plus the entity graph SelfGraph extracted from them.

    docs       anything with .id and .text (benchmark chunks, a patient's reports, knowledge-base cards)
    entities   dicts with id, name, optional type and aliases (list of strings)
    relations  (from_id, to_id, type) triples between those entities
    The benchmark and the product build the same FactGraph from different corpora."""
    docs: list
    entities: list[dict]
    relations: list[tuple[str, str, str]]


def benchmark_corpus() -> Corpus:
    """GraphRAG-Bench medical: the shared chunks plus the HydraDB/SelfGraph snapshot."""
    rows = json.loads(SNAPSHOT.read_text(encoding="utf-8"))
    ents = []
    for r in rows:
        if r["kind"] == "node" and r.get("label") == "Entity":
            e = r["props"]
            try:
                aliases = [a for a in json.loads(e.get("aliases") or "[]") if isinstance(a, str)]
            except (ValueError, TypeError):
                aliases = []
            ents.append({"id": e["id"], "name": e.get("name") or e["id"].split(":", 1)[-1],
                         "type": e.get("type") or "Entity", "aliases": aliases})
    rels = [(r["from_id"], r["to_id"], r["type"]) for r in rows
            if r["kind"] == "edge" and r["from_label"] == "Entity" and r["to_label"] == "Entity"
            and r["props"].get("is_current", True)]
    return Corpus(load(), ents, rels)


class FactGraph:
    def __init__(self, damping: float = 0.5, top_triples: int = 5, unit_weight: float = 0.2, dense_top: int = 100,
                 adj_weight: float = 0.5, window: int = 0, corpus: Corpus | None = None,
                 cache_embeddings: bool = True, verbose: bool = True, whole_doc_tokens: int = 0) -> None:
        self.damping, self.k_t, self.uw, self.dense_top = damping, top_triples, unit_weight, dense_top
        self.window = window
        corpus = corpus or benchmark_corpus()
        self.chunks = corpus.docs
        self.units = split_units(self.chunks, whole_doc_tokens)
        self.by_chunk_pos = {(u.chunk, u.pos): u.id for u in self.units}
        self.unit_tokens = [count(u.text) for u in self.units]
        embed = _embed if cache_embeddings else _embed_nocache

        ents = corpus.entities
        self.ent_names = [e["name"] for e in ents]
        self.ent_types = [e.get("type") or "Entity" for e in ents]
        eidx = {e["id"]: i for i, e in enumerate(ents)}
        n_e, n_u = len(ents), len(self.units)
        self.n_e = n_e

        # name/alias -> entities, for whole-word matching in sentences and in the question
        self.lex: dict[str, list[int]] = defaultdict(list)
        for i, e in enumerate(ents):
            names = [self.ent_names[i]] + [a for a in (e.get("aliases") or []) if isinstance(a, str)]
            for nm in names:
                key = _norm(nm)
                if len(key) >= 3 and len(key.split()) <= MAX_NGRAM:
                    self.lex[key].append(i)

        mentions: dict[int, set[int]] = defaultdict(set)
        for u in self.units:
            for g in set(_ngrams(_WORD.findall(u.text.lower()))):
                for e in self.lex.get(g, ()):
                    mentions[e].add(u.id)
        self.mentions = mentions
        edges: dict[tuple[int, int], float] = defaultdict(float)
        hubs = 0
        for e, us in mentions.items():
            if len(us) > HUB_LIMIT:
                hubs += 1
                continue
            for u in us:
                edges[(e, n_e + u)] += 1.0

        seen: dict[tuple[int, int, str], int] = {}
        for a, b, t in corpus.relations:
            if a in eidx and b in eidx and a != b:
                seen.setdefault((eidx[a], eidx[b], t), len(seen))
        self.triples = list(seen)
        self.triple_text = [f"{self.ent_names[a]} {t.lower().replace('_', ' ')} {self.ent_names[b]}"
                            for a, b, t in self.triples]
        for a, b, _t in self.triples:
            edges[(a, b)] += 1.0

        self.ent_vecs = embed(self.ent_names, "ent")
        self.triple_vecs = embed(self.triple_text, "triple")
        self.unit_vecs = embed([u.text for u in self.units], "unit")
        sims = self.ent_vecs @ self.ent_vecs.T
        np.fill_diagonal(sims, 0)
        syn = 0
        for a, b in zip(*np.nonzero(np.triu(sims) >= SYN_THRESHOLD)):
            edges[(int(a), int(b))] += 1.0
            syn += 1
        del sims
        for u in self.units:
            nxt = self.by_chunk_pos.get((u.chunk, u.pos + 1))
            if nxt is not None and adj_weight > 0:
                edges[(n_e + u.id, n_e + nxt)] += adj_weight

        n = n_e + n_u
        ii, jj, ww = [], [], []
        for (a, b), w in edges.items():
            ii += [a, b]; jj += [b, a]; ww += [w, w]
        adj = sp.csr_matrix((ww, (ii, jj)), shape=(n, n))
        deg = np.asarray(adj.sum(axis=1)).ravel()
        deg[deg == 0] = 1.0
        self.PT = (sp.diags(1.0 / deg) @ adj).T.tocsr()
        if verbose:
            print(f"[factgraph] {n_e} entities, {len(self.triples)} triples, {syn} synonym edges, {n_u} sentences, "
              f"{sum(len(v) for v in mentions.values())} mentions ({hubs} hub entities without mention edges)",
              flush=True)

    # ---- ranking --------------------------------------------------------------------------------------------------
    def _q(self, query: str) -> np.ndarray:
        return embedder().encode([QUERY_PREFIX + query], normalize_embeddings=True).astype("float32")[0]

    def dense(self, q: np.ndarray) -> np.ndarray:
        return self.unit_vecs @ q

    def rank(self, query: str) -> tuple[list[int], list[str]]:
        q = self._q(query)
        reset = np.zeros(self.PT.shape[0], dtype="float64")
        tsims = self.triple_vecs @ q
        top_t = np.argsort(-tsims)[: self.k_t]
        for t in top_t:
            a, b, _ = self.triples[t]
            w = max(float(tsims[t]), 0.0)
            reset[a] += w
            reset[b] += w
        # entities the question names outright (whole words), weighted down when they are everywhere
        for g in set(_ngrams(_WORD.findall(query.lower()))):
            for e in self.lex.get(g, ()):
                reset[e] += 1.0 / np.log(2 + len(self.mentions.get(e, ())))
        ds = self.dense(q)
        top_u = np.argsort(-ds)[: self.dense_top]
        lo, hi = float(ds[top_u[-1]]), float(ds[top_u[0]])
        for u in top_u:
            reset[self.n_e + u] += self.uw * (float(ds[u]) - lo) / (hi - lo + 1e-9)
        reset /= reset.sum()
        x = reset.copy()
        for _ in range(30):
            x = (1 - self.damping) * reset + self.damping * (self.PT @ x)
        self.last_x, self.last_top_t = x, top_t   # kept for the graph view (ng/viz.py)
        order = list(np.argsort(-x[self.n_e:]))
        return order, [self.triple_text[t] for t in top_t]

    # ---- context --------------------------------------------------------------------------------------------------
    def fill(self, order: list[int], budget: int) -> tuple[str, list[dict]]:
        """Take sentences best-first (with `window` lead-in sentences) until the budget, then show them grouped by
        source chunk in reading order, groups ordered by their best sentence. One [n] per chunk group."""
        picked: dict[int, None] = {}
        used = 0
        groups_seen: set[str] = set()
        for u in order:
            want = [u]
            for k in range(1, self.window + 1):
                prev = self.by_chunk_pos.get((self.units[u].chunk, self.units[u].pos - k))
                if prev is not None:
                    want.insert(0, prev)
            new = [w for w in want if w not in picked]
            if not new:
                continue
            ch = self.units[u].chunk
            cost = sum(self.unit_tokens[w] + 1 for w in new) + (0 if ch in groups_seen else 6)
            if used + cost > budget:
                if used > budget * 0.9:
                    break
                continue
            for w in new:
                picked[w] = None
            groups_seen.add(ch)
            used += cost
        groups: dict[str, list[int]] = {}
        for u in picked:  # insertion order = rank order, so groups come out best-first
            groups.setdefault(self.units[u].chunk, []).append(u)
        passages, lines = [], []
        for n, (ch, us) in enumerate(groups.items(), 1):
            us.sort(key=lambda w: self.units[w].pos)
            text, prev = "", None
            for w in us:
                gap = prev is not None and self.units[w].pos != self.units[prev].pos + 1
                text += (" ... " if gap else (" " if text else "")) + self.units[w].text
                prev = w
            passages.append({"n": n, "id": ch, "text": text})
            lines.append(f"[{n}] {text}")
        return "\n\n".join(lines), passages

    # ---- arms -----------------------------------------------------------------------------------------------------
    def factgraph(self, query: str, budget: int = config.CONTEXT_TOKENS, with_facts: bool = True) -> Retrieved:
        """with_facts: the top relations matched to the question go first, as one more numbered item, and their
        tokens come out of the same budget."""
        t = time.perf_counter()
        order, facts = self.rank(query)
        head = ""
        if with_facts and facts:
            head = "Graph facts (relations between the question's entities): " + "; ".join(facts) + "."
            budget -= count(head) + 4
        context, passages = self.fill(order, budget)
        if head:
            passages = [{"n": 1, "id": "graph", "text": head}] + [{**p, "n": p["n"] + 1} for p in passages]
            context = "\n\n".join(f"[{p['n']}] {p['text']}" for p in passages)
        return Retrieved(context, passages, facts, time.perf_counter() - t)

    def fusion(self, query: str, budget: int = config.CONTEXT_TOKENS, mode: str = "interleave",
               with_facts: bool = False) -> Retrieved:
        """Graph and dense rankings together. On dev the two arms won on different questions (92 vs 90), so each
        finds sentences the other misses. interleave: take turns, best first, skipping repeats. rrf: reciprocal-rank
        fusion of the two lists."""
        t = time.perf_counter()
        q = self._q(query)
        g_order, facts = self.rank(query)
        d_order = list(np.argsort(-self.dense(q)))
        if mode == "rrf":
            fused: dict[int, float] = defaultdict(float)
            for ranking in (g_order[:200], d_order[:200]):
                for r, u in enumerate(ranking):
                    fused[int(u)] += 1.0 / (60 + r + 1)
            order = sorted(fused, key=lambda u: -fused[u])
        else:
            order, seen = [], set()
            for a, b in zip(d_order, g_order):
                for u in (int(a), int(b)):
                    if u not in seen:
                        seen.add(u)
                        order.append(u)
        head = ""
        if with_facts and facts:
            head = "Graph facts (relations between the question's entities): " + "; ".join(facts) + "."
            budget -= count(head) + 4
        context, passages = self.fill(order, budget)
        if head:
            passages = [{"n": 1, "id": "graph", "text": head}] + [{**p, "n": p["n"] + 1} for p in passages]
            context = "\n\n".join(f"[{p['n']}] {p['text']}" for p in passages)
        return Retrieved(context, passages, facts, time.perf_counter() - t)

    def precise(self, query: str, budget: int = config.CONTEXT_TOKENS, pool: int = 60, graph: bool = True) -> Retrieved:
        """Precision over length: the top `pool` sentences (graph+dense fusion, or dense alone for the control) are
        re-scored by a cross-encoder that reads question and sentence together, and the best fill the budget. With
        gold evidence as context (~130 tokens) the same model and judge reach 92, so what is left to win is how
        exact the context is."""
        t = time.perf_counter()
        q = self._q(query)
        d_order = [int(u) for u in np.argsort(-self.dense(q))[:200]]
        facts: list[str] = []
        if graph:
            g_order, facts = self.rank(query)
            fused: dict[int, float] = defaultdict(float)
            for ranking in (g_order[:200], d_order):
                for r, u in enumerate(ranking):
                    fused[int(u)] += 1.0 / (60 + r + 1)
            cands = sorted(fused, key=lambda u: -fused[u])[:pool]
        else:
            cands = d_order[:pool]
        sc = sentence_reranker().scores(query, cands, [self.units[u].text for u in cands])
        order = [u for _, u in sorted(zip(sc, cands), key=lambda p: -p[0])]
        context, passages = self.fill(order, budget)
        return Retrieved(context, passages, facts, time.perf_counter() - t)

    def vector_sent(self, query: str, budget: int = config.CONTEXT_TOKENS) -> Retrieved:
        t = time.perf_counter()
        order = list(np.argsort(-self.dense(self._q(query))))
        context, passages = self.fill(order, budget)
        return Retrieved(context, passages, [], time.perf_counter() - t)


def _embed(texts: list[str], kind: str) -> np.ndarray:
    digest = hashlib.sha1("\n".join(texts).encode()).hexdigest()[:12]
    cache = config.CACHE / f"{kind}_emb_{digest}.npy"
    if cache.exists():
        return np.load(cache)
    vecs = embedder().encode(texts, batch_size=64, normalize_embeddings=True, show_progress_bar=False).astype("float32")
    config.CACHE.mkdir(parents=True, exist_ok=True)
    np.save(cache, vecs)
    return vecs


def _embed_nocache(texts: list[str], kind: str) -> np.ndarray:
    """For patient data: vectors stay in memory, nothing derived from a report is written to disk."""
    if not texts:
        return np.zeros((0, embedder().get_sentence_embedding_dimension()), dtype="float32")
    return embedder().encode(texts, batch_size=64, normalize_embeddings=True, show_progress_bar=False).astype("float32")


SENT_RERANK_MODEL = "BAAI/bge-reranker-v2-m3"


class SentenceReranker:
    """Cross-encoder for sentences, scores cached on disk per (model, query, sentence id) so arms share them."""

    def __init__(self) -> None:
        import sqlite3
        import threading

        import torch
        from sentence_transformers import CrossEncoder

        self.model = CrossEncoder(SENT_RERANK_MODEL, device="cuda" if torch.cuda.is_available() else "cpu",
                                  max_length=512)
        config.CACHE.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(config.CACHE / "rerank_sent.sqlite", check_same_thread=False, timeout=120)
        self.db.execute("CREATE TABLE IF NOT EXISTS s (k TEXT PRIMARY KEY, v REAL)")
        self.lock = threading.Lock()

    def scores(self, query: str, ids: list[int], texts: list[str]) -> list[float]:
        keys = [hashlib.sha1(f"{SENT_RERANK_MODEL}|{query}|u{i}".encode()).hexdigest() for i in ids]
        with self.lock:
            got = dict(self.db.execute(f"SELECT k, v FROM s WHERE k IN ({','.join('?' * len(keys))})", keys).fetchall())
        todo = [j for j, k in enumerate(keys) if k not in got]
        if todo:
            vals = self.model.predict([(query, texts[j]) for j in todo], batch_size=32, show_progress_bar=False)
            with self.lock:
                self.db.executemany("INSERT OR REPLACE INTO s VALUES (?, ?)", [(keys[j], float(v)) for j, v in zip(todo, vals)])
                self.db.commit()
            for j, v in zip(todo, vals):
                got[keys[j]] = float(v)
        return [got[k] for k in keys]


_sent_rr: SentenceReranker | None = None


def sentence_reranker() -> SentenceReranker:
    global _sent_rr
    if _sent_rr is None:
        _sent_rr = SentenceReranker()
    return _sent_rr


_graphs: dict[tuple, FactGraph] = {}


def graph(**kw) -> FactGraph:
    key = tuple(sorted(kw.items()))
    if key not in _graphs:
        _graphs[key] = FactGraph(**kw)
    return _graphs[key]
