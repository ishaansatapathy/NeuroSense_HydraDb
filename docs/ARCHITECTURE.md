# Architecture

One retriever, two corpora. The engine that is scored on GraphRAG-Bench is the same code that answers a stroke
patient's "why this exercise?" question. Only the corpus it is built from changes.

```mermaid
flowchart LR
    subgraph Sources
        B[GraphRAG-Bench medical<br/>495 chunks]
        R[Patient reports<br/>identifiers masked]
        K[Rehab knowledge base<br/>rehab/kb.py]
    end

    subgraph HydraDB["HydraDB 0.5 via SelfGraph"]
        SB[(corpus graph<br/>7,474 entities, 8,193 relations)]
        SP[(patient_&lt;id&gt;<br/>extracted lesions, findings, drugs)]
        SK[(rehab_kb<br/>exercise, impairment, study, precaution)]
    end

    B -- "LLM extraction" --> SB
    R -- "LLM extraction, event_time, PHI regex" --> SP
    K -- "insert.facts" --> SK

    subgraph Engine["ng/factgraph.py: FactGraph(Corpus)"]
        C[Corpus<br/>texts + entities + relations]
        G[sentence graph<br/>entity-mentioned-in-sentence<br/>entity-relation-entity<br/>entity-synonym-entity<br/>sentence-next-sentence]
        P[Personalized PageRank<br/>seeds: named entities,<br/>closest relations, dense reset]
        D[dense sentence ranking]
        F[RRF fusion<br/>-> token budget<br/>-> numbered context]
        C --> G --> P --> F
        C --> D --> F
    end

    SB -- "snapshot" --> C
    B --> C
    SP -- "export_facts" --> C
    SK -. "kb_facts (same facts)" .-> C
    R --> C
    K -- "one card per item" --> C

    F --> A[answer: cited, refusal retried<br/>with 2x budget]
    A --> BE[benchmark: strict judge,<br/>paired bootstrap]
    A --> APP[rehab app Ask:<br/>citations checked,<br/>answer language fixed]
```

## The pieces

| Piece | File | What it does |
|---|---|---|
| Corpus | `ng/factgraph.py` (`Corpus`, `benchmark_corpus`) | Texts with ids, entities (id, name, type, aliases), relations (from, to, type). |
| Sentence graph | `ng/factgraph.py` (`FactGraph.__init__`) | Splits texts into sentences, links an entity to every sentence that names it (whole words, up to 6-word names, hubs over 400 sentences skipped), adds SelfGraph relations, synonym edges (cosine ≥ 0.88) and next-sentence edges. |
| Ranking | `FactGraph.rank`, `FactGraph.fusion` | PPR (damping 0.5, 30 steps) seeded by the 5 relations closest to the question, the entities it names, and a small dense reset on its top 100 sentences; fused with dense sentence ranking by reciprocal rank. |
| Context | `FactGraph.fill` | Takes sentences best-first up to the token budget, then groups them by source in reading order, one `[n]` per source. |
| Answer | `ng/answer.py`, `ng/run.py` | Prompt v2 (direct, cited, partial answers allowed). If the answer is still "the context does not say", retrieve again with twice the budget, once. |
| Benchmark | `ng/run.py`, `ng/score.py`, `ng/strict_eval.py` | Same model, budget and prompt for every arm; the benchmark's own metric with its silent failures fixed. |
| Product engine | `rehab/engine.py` | Builds the same `FactGraph` per patient: reports + SelfGraph extraction from HydraDB + KB entities and paths. In memory only; rebuilt when reports or the patient graph change. |
| Ask | `rehab/ask.py` | Emergency and medication questions get fixed text before any retrieval. Rule findings from the reports come first, then the engine's context. Every fact sentence must cite; unknown citations are flagged. Hindi and Hinglish questions get an explicit answer language. Falls back to the SelfGraph walk over HydraDB if the engine cannot be built. |
| Plan | `rehab/plan.py`, `rehab/rules.py` | Deterministic: precautions from report rules, impairments from camera ratios, exercises and blocks read as paths from HydraDB. No LLM decides what is safe. |

## Why sentences, why a graph

With a 2,000-token budget, chunk RAG reads about four 512-token chunks, and 30% of its answers on dev were "the
context does not say" even though the fact was in the corpus. Reading sentences instead lets the same budget cover 20
to 40 facts from across the corpus. The graph decides which: sentences that name the question's entities, or entities
related to them, rank up even when their wording is far from the question.

On 1,752 test questions this is +6.3 points over chunk RAG (CI [+5.0, +7.6]). A dense index over the same sentences
(our control) ties the graph overall, so most of the gain is the fact-level reading. What the graph adds is a reason
for every sentence: the entity and relation path that brought it in (`python -m ng.viz`), and in the product, paths
that the safety rules and the plan can follow.

## Limits

- The product engine runs on a small corpus (one patient + 80 KB cards). The benchmark settings are used unchanged,
  not tuned for it.
- The patient graph is only as good as SelfGraph's extraction of that patient's reports; the rule findings and the
  report text itself are always in the corpus, so a missed entity lowers ranking, it does not hide the report.
- Not clinically validated. Plans and answers are drafts for a physiotherapist.
