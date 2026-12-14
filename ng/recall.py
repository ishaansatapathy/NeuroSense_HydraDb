"""
Evidence recall without an LLM: for each gold evidence sentence, is (almost) all of it present in the retrieved
context? Containment is measured on content words, so line breaks and punctuation do not matter. This shows whether
retrieval found what the answer needs, separately from how well the model then wrote the answer.
"""
from __future__ import annotations

import re

_WORD = re.compile(r"[a-z0-9]+")
_STOP = set("a an the of to in and or for is are was were be by with on at as that this it its from may can".split())


def _words(text: str) -> list[str]:
    return [w for w in _WORD.findall(text.lower()) if w not in _STOP]


def contains(context: str, sentence: str, threshold: float = 0.8) -> bool:
    need = _words(sentence)
    if not need:
        return True
    have = set(_words(context))
    return sum(w in have for w in need) / len(need) >= threshold


def statements(items: list[str]) -> list[str]:
    """The dataset joins several statements with '; ' inside one string: score each statement on its own."""
    return [s.strip() for item in items for s in item.split(";") if s.strip()]


def evidence_recall(context: str, evidence: list[str]) -> float | None:
    """Share of gold evidence statements found; None when the question has no gold evidence."""
    ev = statements(evidence)
    if not ev:
        return None
    return sum(contains(context, e) for e in ev) / len(ev)


def evidence_recall_strict(passages: list[str], evidence: list[str]) -> float | None:
    """Stricter: a gold statement counts only when one passage holds it on its own. Pooling words across the whole
    context (evidence_recall) can flatter a context made of many short pieces; this cannot."""
    ev = statements(evidence)
    if not ev:
        return None
    return sum(any(contains(p, e) for p in passages) for e in ev) / len(ev)
