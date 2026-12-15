"""
Does each sentence of an answer say only what its cited items say? A deterministic check, no LLM.

The knowledge base names its things the same way everywhere (exercise, study, precaution, impairment, measurement,
lesion site). A sentence that names one of them must cite at least one item whose text names it too. That catches
the failure we saw live: "The Big CACTUS trial supports picture naming practice and mirror practice [7]" where item
[7] never mentions mirror practice.

It cannot judge a sentence that names nothing from the KB (it reports those as "unchecked"), and it checks names, not
meaning: "X is not supported by Y [n]" passes if [n] names both.
"""
from __future__ import annotations

import re
from functools import lru_cache

from . import kb

_WORD = re.compile(r"[a-z0-9]+")
_SENT = re.compile(r"(?<=[.!?।])\s+")
_CITE = re.compile(r"\[(\d+)\]")


def _norm(text: str) -> str:
    return " " + " ".join(_WORD.findall(text.lower())) + " "


def _short(title: str) -> str:
    """'Big CACTUS RCT: self-managed ...' -> 'Big CACTUS RCT'; 'GRASP programme and its RCT (Harris ...)' -> 'GRASP'."""
    t = re.split(r"[:(]", title)[0].strip()
    return t


@lru_cache(maxsize=1)
def names() -> dict[str, str]:
    """normalised phrase -> display name, longest first so 'open hand wide' wins over 'hand'."""
    out = {}
    for x in kb.EXERCISES.values():
        out[_norm(x["name"])] = x["name"]
    for e in kb.EVIDENCE.values():
        for n in {e["title"], _short(e["title"])}:
            if len(_WORD.findall(n.lower())) >= 2 and not n.lower().startswith(("cochrane review", "systematic review")):
                out[_norm(n)] = _short(e["title"])
    for table in (kb.IMPAIRMENTS, kb.PRECAUTIONS, kb.MEASUREMENTS, kb.LESION_SITES):
        for v in table.values():
            nm = re.split(r"\s\(", v[0])[0]          # drop "(finger extension)" style tails for matching
            if len(_WORD.findall(nm.lower())) >= 2:
                out[_norm(nm)] = nm
    return dict(sorted(out.items(), key=lambda kv: -len(kv[0])))


def mentioned(text: str) -> list[str]:
    t, found = _norm(text), []
    for key, display in names().items():
        if key in t:
            found.append(display)
            t = t.replace(key, " ")                  # a longer name consumes its words
    return found


def check(answer: str, items: list[dict]) -> list[dict]:
    """One row per sentence: supported | unsupported (with the names no cited item mentions) | uncited (names a KB
    thing without a citation) | unchecked (cites, but names nothing from the KB) | plain (neither)."""
    by_n = {i["n"]: _norm(i["text"]) for i in items}
    rows = []
    # within one paragraph or list item, a sentence without [n] is read with the next [n] that follows it
    # ("1. Make a fist: close slowly. It is supported by GRASP [7]." cites [7] for both sentences)
    sents: list[tuple[str, list[int]]] = []
    every = sorted({int(n) for n in _CITE.findall(answer)})
    for para in (p for p in re.split(r"\n+", answer.strip()) if p.strip()):
        para = re.sub(r"^\s*(\d+[.)]|[-*•])\s+", "", para.strip()).replace("**", "")
        if para.endswith(":") and not _CITE.search(para):   # an intro to a list is backed by what the list cites
            sents.append((para, every))
            continue
        ss = [p for p in _SENT.split(para) if p.strip()]
        own = [[int(n) for n in _CITE.findall(s)] for s in ss]
        nxt: list[int] = []
        for k in range(len(ss) - 1, -1, -1):
            nxt = own[k] or nxt
            sents.append((ss[k], own[k] or nxt))
        sents[len(sents) - len(ss):] = sents[len(sents) - len(ss):][::-1]
    for s, cites in sents:
        names_here = mentioned(_CITE.sub(" ", s))
        if not names_here:   # no KB claim to check: advice like "ask your therapist", or a claim in other words
            rows.append({"sentence": s, "status": "unchecked" if cites else "plain", "cites": cites})
            continue
        if not cites:
            rows.append({"sentence": s, "status": "uncited", "names": names_here, "cites": []})
            continue
        cited_text = " ".join(by_n.get(n, "") for n in cites)
        missing = [nm for nm in names_here if _norm(nm) not in cited_text]
        rows.append({"sentence": s, "status": "unsupported" if missing else "supported", "cites": cites,
                     "names": names_here, **({"missing": missing} if missing else {})})
    return rows
