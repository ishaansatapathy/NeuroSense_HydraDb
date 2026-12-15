# NeuroSense Graph

**Graph RAG on HydraDB + SelfGraph, measured fairly against vector RAG, and used for something real: turning a
stroke survivor's reports and a webcam test into a rehab plan with the evidence path behind every exercise.**

Built for *Prove It: the HydraDB Hackathon* (medical track), 13–15 Dec 2026. Part of NeuroSense, a home stroke
hand-and-arm rehab project. Go-to-market: [docs/PITCH.md](docs/PITCH.md). Judge Q&A: [docs/QA.md](docs/QA.md).
Architecture: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md). Research behind the decisions:
[docs/research/](docs/research/README.md).

> Not clinically validated, not approved. Plans are drafts for a physiotherapist to review.

## Two parts, one stack

| | Benchmark engine (`ng/`) | Rehab app (`rehab/`) |
|---|---|---|
| SelfGraph | LLM extraction of the GraphRAG-Bench medical corpus (495 chunks → 7,474 entities, typed relations, provenance) | LLM extraction of each patient report with a clinical schema, `event_time` per report, PHI regexes masked before storage; curated rehab facts written with `insert.facts` |
| HydraDB | System of record for the corpus graph, exported once for in-memory PPR | `rehab_kb` namespace (exercises, impairments, measurements, studies, precautions) and one `patient_<id>` namespace per patient; plans read paths live (`neighbors`), erasure is `drop_namespace` |
| Retrieval / reasoning | Sentence-level graph: entity → sentence mention links, SelfGraph relations, synonym edges; HippoRAG-2-style Personalized PageRank picks *sentences* from anywhere in the corpus, fused with dense ranking | **The same engine** (`rehab/engine.py`) built per patient from their reports + SelfGraph extraction + the KB, for cited answers; deterministic rules + camera ratios + graph paths → plan with path cards |

One retriever, two corpora: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

### The full NeuroSense app (`neurosense/`)

The rest of the product lives in [neurosense/](neurosense/README.md): a React web app and FastAPI server for guided
home sessions. It covers:

- webcam hand tracking with MediaPipe, with pose matching and on-screen guidance;
- a CT scan pipeline with a CT gate, calibration and Grad-CAM;
- report text extraction with PDF export;
- a stroke knowledge base built from public-domain and CC BY sources, with a RAG assistant;
- clinic accounts with consent and audit logging;
- Docker and nginx deployment;
- an optional ESP32 glove.

It has its own tests, which run from inside that folder with `pytest`. Trained model weights (`*.joblib`, `*.pt`) are
not committed; its `train_*.py` scripts rebuild them. Without the scan model the app returns clearly labelled placeholder results.

## Benchmark: does the graph beat vector RAG?

[GraphRAG-Bench](https://github.com/GraphRAG-Bench/GraphRAG-Benchmark) (ICLR 2026), medical subset, commit `fdbab59`:
2,062 questions with gold answers and gold evidence over NCCN patient guidelines.

**Fairness, decided before the test run:**

- **Split.** The dataset has no official split, so we declared one: 15% dev / 85% test by hash of the question id
  (`ng/data.py`). Every setting was chosen on dev; every reported number is on test.
- **Same everything except retrieval.** Same corpus text, same answer model (gpt-4o-mini, temperature 0, seed 42),
  same prompt, same **2,000-token context budget** for every arm.
- **An honest control.** The graph arms read sentences, not 512-token chunks. To show the gain comes from the graph and
  not only from cutting text smaller, `vector_sent` ranks the *same sentences* by dense similarity alone, with the same
  grouping and budget. The graph has to beat that too.
- **No gold labels at query time.** Question types are never used for routing.
- **Scorer.** The benchmark's `answer_correctness` (its prompts, judge settings, weights and embedding model), run by
  `ng/strict_eval.py`, which fixes the pinned evaluator's silent failures (GraphRAG-Bench issue #61): a judge reply in
  ```json fences scored 0, a validation error dropped the sample from the average, a 30 s timeout cut long judgements,
  and a judge reply listing a statement as a bare string was rejected. That last one hit exactly the answers that say
  "the context does not say", so dropping it flattered weak arms. Every sample is scored; failures would be counted.
- **Statistics.** Paired bootstrap 95% intervals on the same questions, with win/loss counts.

**The idea.** With a 2,000-token budget, chunk retrieval reads about four 512-token passages. On dev, 30% of the
vector baseline's answers were "the context does not say" (they scored 0.31 against 0.74 for the rest): the fact was
in the corpus, just not in those four chunks. The graph knows which sentences mention which entities, and which
entities are related, so it can spend the same budget on 20–40 sentences about the question's entities, taken from
across the corpus.

```
question ──► entities named in it + relations most similar to it (seeds)
                  │
                  ▼
   Personalized PageRank over   entity ─mentioned in─► sentence      (101,936 links)
   the HydraDB/SelfGraph graph  entity ─relation────► entity         (8,193 relations)
                                entity ─synonym─────► entity         (7,389 pairs)
                                sentence ─next──────► sentence
                  │
                  ▼
   sentence ranking ──RRF──► dense sentence ranking ──► 2,000-token context, grouped by source, numbered
```

**Arms**

| Arm | Retrieval |
|---|---|
| `vector` | the standard baseline: bge-base-en-v1.5 + exact FAISS over 512-token chunks, top chunks up to the budget |
| `vector_sent` | control: the same 8,793 sentences ranked by dense similarity alone |
| `factgraph` | Personalized PageRank over the entity–sentence graph alone, plus the top matched relations as one line (dev only) |
| `fusion_rrf` | **main graph arm:** reciprocal-rank fusion of the PageRank ranking and the dense sentence ranking |

Tried on dev and dropped (numbers in `runs/`): cross-encoder reranking of chunks (`vector_rr`, `graph_rr`: it *lowered*
answer accuracy), PPR over chunks (`hippo`), a PPR settings sweep (no setting beat the defaults beyond noise), and
extra PPR seeds from entities whose names embed close to the question (top 5/10/20: evidence recall moved within
±1.7 points per type, Fact down, Complex and Creative up; dropped as noise).
`fusion_rrf` was chosen on dev before the test run.

See the graph a question walks: `python -m ng.viz --id Medical-baed6d13` → `runs/graph_view.html`.

**Results:** [runs/RESULTS.md](runs/RESULTS.md) (generated by `make eval`).

**Test split, 1,752 questions, every one judged (0 failed):**

| Arm | Fact | Complex | Summarize | Creative | **All** | USD / 1k questions | retrieval p50 |
|---|---|---|---|---|---|---|---|
| `vector` (standard RAG) | 62.63 | 60.70 | 67.43 | 38.91 | **60.82** | 0.28 | 19 ms |
| `vector_sent` (control) | 67.80 | 66.83 | 74.38 | 50.64 | **67.03** | 0.33 | 20 ms |
| `fusion_rrf` (graph) | 68.40 | 66.30 | 72.05 | 53.02 | **67.09** | 0.33 | 49 ms |

- **Graph RAG beats standard vector RAG by +6.27 points** (paired bootstrap 95% CI [+5.00, +7.60]; 960 wins,
  727 losses), on every question type: Fact +5.8, Complex +5.6, Summarize +4.6, Creative **+14.1**.
- **It does not beat our own sentence-level control:** +0.06 overall (CI [−0.75, +0.88]), a tie. Most of the gain
  comes from retrieving at fact level rather than in 512-token chunks; a dense index over the same sentences gets
  there too. We report this rather than hide it. The graph is ahead on Creative (+2.4, CI crosses 0) and behind on
  Summarize (−2.3, CI [−4.1, −0.6]).
- **What the graph adds that the control cannot:** every chosen sentence comes with the entities and relations that
  led to it (`python -m ng.viz`), and in the rehab app the same HydraDB graph gives safety blocking and a patient
  timeline across reports, which similarity search cannot guarantee.
- **Cost:** +18% prompt tokens over standard RAG (sentences fill the 2,000-token cap more fully than whole chunks;
  the control uses the same tokens and scores the same), +30 ms retrieval on an RTX 4050 laptop.
- On dev the graph was +1.5 over the control (not significant); the test split settled it as a tie.
- **Bigger context did not help the graph.** On dev, a 4,000-token budget lifted standard RAG by +3.1 but not the
  graph arm (68.1 vs 69.0 at 2,000 tokens); the graph's lead shrank to +4.2 (CI [+1.4, +6.9]). With the gold evidence
  as context (~130 tokens) the same model and judge reach **92.1**: what limits every arm is how precise the context
  is, not how long.
- **A stronger answer model keeps the lead.** Pilot with Gemini 4 Neon as the answer model for both arms (81 dev
  questions, same judge): standard RAG 61.2, graph 67.2, lead **+6.1** (CI [+0.3, +12.4]), against +4.7 with
  gpt-4o-mini on the same questions. A bigger model added ~3 points to each arm; the context is still the limit.
- **Shipped answer settings (`make final`).** Chosen on dev: prompt v2 (direct, cited, partial answers allowed) and
  one retry with twice the budget when the answer is still "the context does not say", applied to both arms. On a
  stratified 600-question test sample (every one judged, 0 failed):

  | Arm | Fact | Complex | Summarize | Creative | **All** | same questions, v1 | retried | USD |
  |---|---|---|---|---|---|---|---|---|
  | `vector` | 65.07 | 68.84 | 70.47 | 49.11 | **65.4** | 59.0 | 189 | 0.279 |
  | `fusion_rrf` | 69.47 | 70.64 | 72.35 | 56.22 | **69.0** | 67.1 | 102 | 0.255 |
  | `vector_sent` (control) | 70.23 | 72.33 | 75.48 | 55.86 | **70.3** | – | 107 | 0.257 |

  The graph still wins, **+3.6** (CI [+1.8, +5.6]; 199 wins, 150 losses), and is now *cheaper*: standard RAG refuses
  more often, so it pays for nearly twice as many retries. The lead is smaller than with v1 (+8.1 on these questions)
  because the retry gives standard RAG a 4,000-token second look, which is where most of its gain comes from.
  The sentence control is again level with the graph: −1.2 for the graph (CI [−2.7, +0.1]; 242 wins, 254 losses),
  and +4.9 over standard RAG. Same conclusion as on the full test split: reading at sentence level is what beats
  chunk RAG; the graph's PageRank adds explanation and structure, not accuracy, on this benchmark.
- **Stroke check (self-made, on the app's own data).** The public benchmark is about cancer, so we also ran both
  retrievers on what the app answers from: the rehab knowledge base cards plus the synthetic demo patient's reports.
  94 questions and gold answers are generated from `rehab/kb.py` by fixed templates (no LLM, frozen in
  `rehab/stroke_questions.json`): 61 one-hop (the answer is on one card) and 33 multi-hop (it needs links between
  cards, e.g. "which exercises are supported by this study?"). Same answer model, app prompt and judge for both arms;
  vector ranks whole cards. `python -m rehab.stroke_eval`. This is weaker evidence than the public benchmark: we wrote
  the templates, and the set is small.

  | Budget | Arm | One-hop | Multi-hop | **All** |
  |---|---|---|---|---|
  | 1,600 (app) | vector | 91.0 | 75.3 | **85.5** |
  | 1,600 (app) | graph | 90.2 | 81.8 | **87.2** |
  | 500 | vector | 89.5 | 72.0 | **83.3** |
  | 500 | graph | 88.9 | 77.1 | **84.8** |

  Multi-hop: graph **+6.5** (CI [+0.5, +13.1]; 21 wins, 12 losses) at 1,600 tokens and +5.1 (CI [+0.3, +10.5]) at
  500. One-hop: level (−0.9 and −0.6). Overall +1.7 and +1.4, CIs cross 0.
  **Read with care:** the first, pre-declared run lost (−2.5 at 1,600 tokens, −10.1 at 500;
  `runs/strict_stroke_sentunits_*`): cutting short cards into sentences separated a dose or a study from the
  exercise it belongs to. We then kept documents under 200 tokens whole (benchmark unaffected, its chunks are 512
  tokens) and reran on the same questions. The fix is principled, but it was made after seeing this result.

  **Held-out check (the number to quote).** To remove that doubt we wrote a second set with new templates (97
  questions, no overlap; `rehab/stroke_questions_holdout.json`, committed before its only run) and ran it once on
  the final engine:

  | Budget | Arm | One-hop | Multi-hop | **All** |
  |---|---|---|---|---|
  | 1,600 (app) | vector | 78.6 | 87.2 | **81.8** |
  | 1,600 (app) | graph | 80.4 | 87.6 | **83.1** |
  | 500 | vector | 79.4 | 83.4 | **80.9** |
  | 500 | graph | 78.8 | 85.4 | **81.3** |

  Graph +1.3 overall (CI [−1.7, +4.3]) and +0.5 on multi-hop (CI [−5.6, +6.9]): **a tie**. The +6.5 multi-hop lead
  on the first set did not replicate on new questions. On the app's own data the graph engine is as accurate as
  vector RAG, not better; what it adds there is the structure (paths, blocks, verification) the app is built on.
- Not compared: Microsoft GraphRAG, LightRAG and others were not rerun here, and published numbers came from the
  pinned scorer that silently drops 8–13% of samples, so they are not comparable with these.

## Rehab app

```bash
make app            # http://127.0.0.1:8765  (loads the rehab KB into HydraDB first)
make rehab-demo     # ingest the synthetic demo patient's reports through SelfGraph
```

1. **Reports.** Typed text, or a photo transcribed by the OpenAI API after an explicit consent tick; a person checks
   the draft before saving. Each report becomes a SelfGraph source in the patient's HydraDB namespace.
2. **Safety check.** BE-FAST questions; any yes ends the session with an emergency screen (fixed code).
3. **Camera test, in the browser (MediaPipe).** Face: smile lift, mouth level at rest, eyebrow lift, eye closure.
   Hand: opening and open-close speed, each side. Only numbers are sent. Tracking below 60% → results not used.
4. **Plan.** Precautions with the report quote they came from; impairments as *confirmed / borderline / unmeasured*;
   exercises with path cards (source → impairment → exercise → study) read from HydraDB; blocked exercises with reasons;
   data-quality flags (haemolysed sample, conflicting sex across reports, unreadable handwriting).
5. **Ask.** "Why this exercise?", in English, Hindi or Hinglish. Emergency and medicine questions get fixed text
   before any retrieval. Otherwise the benchmark engine, built over this patient's reports (identifiers masked), their
   SelfGraph extraction and the KB, picks the context; every fact sentence cites `[n]`, unknown citations are flagged,
   and the answer may not recommend anything the context does not state. Answers come back in the question's language.
   On the demo patient (111 entities and relations, 168 sentences) retrieval takes 120–160 ms on a laptop CPU; the
   patient graph is built once (~40 s with model loading, in the background at startup).

What the knowledge base changes compared with the original NeuroSense catalogue (sources in `rehab/kb.py`):
`arm_raise` overhead → shoulder flexion **capped at shoulder height** (AHA/ASA 2026 rates overhead pulleys Class 3:
Harm with a weak or painful shoulder); `wrist_circle` → wrist extension with the forearm supported; new: timed
open-close, cup to mouth, trunk-restrained reach, table push-up, finger to nose, forearm turn (scored only
full/partial/none), mirror practice, and four face exercises for central facial palsy. Four existing poses
(`thumbs_up`, `peace_sign`, `shaka`, `rock_on`) have no evidence of their own and are kept only as finger
individuation practice.

**Face, honestly.** Post-stroke facial palsy is usually *central* (lower face). Evidence for facial exercise is weak:
one RCT of 99 subacute patients (Konecny 2011) and a 2020 systematic review rating the evidence low quality.
MediaPipe face landmarks measure symmetry; no study has validated them against House-Brackmann or eFACE, so we report
a symmetry ratio, not a grade. If the forehead or eye closure is also weak, face exercises pause and the plan asks for
a doctor's review (it may be a peripheral, Bell's-type palsy).

## Run everything

```bash
make setup                 # pipeline venv + the benchmark evaluator's own venv
cp .env.example .env       # OPENAI_API_KEY=...
make hydradb-up            # HydraDB 0.5.0 in Docker, loopback 17687/18443/19090
make graph                 # SelfGraph extraction into HydraDB (~14 min), then the snapshot
make tune                  # dev split only
make eval                  # test split: recall, answers, strict scores, runs/RESULTS.md
make test
make hydradb-down          # always a 60 s graceful stop
```

### Run the app

The patient app is the NeuroSense web app. Its landing page has one **Start the app** button, which opens a guest
session and goes straight to the exercises. It speaks 14 languages, and a pose done cleanly in two sessions in a row
steps up to the next harder one. Its **Evidence plan** link opens the graph RAG plan, served under
the same address at `/evidence/`.

```bash
cd neurosense && python -m uvicorn server:app --port 8000      # exercises, progress, scan, assistant API
cd neurosense/website && npm ci && npm run dev                 # the app on http://localhost:5173
python -m rehab.app                                            # evidence plan (graph RAG) on http://127.0.0.1:8765
```

## Engineering notes (things we hit and how we handled them)

- **HydraDB 0.5.0, local store, after a restart: every write fails** with `PutMode::Update not yet implemented by
  LocalFileSystem` (hydra-db/hydradb#318, fixed on main, not yet released). `make hydradb-reset` moves the old store
  aside and starts clean; the benchmark graph survives as `data/snapshot.json`.
- **`Evidence` is a reserved SelfGraph entity type**; rehab studies are typed `Study`.
- **Seeding speed.** SelfGraph's `retrieve(query)` seeds by scanning every entity over Bolt (~16 s/query on 7k
  entities). `search(kinds=["entity"])` + `retrieve(entity_ids=...)` gives the same seeds ~20x faster; PPR on an
  in-memory projection of the HydraDB graph takes ~0.1 s.
- **Why chunk-level PPR only tied with vector.** Two reasons. First, it seeded from query-to-entity-name similarity, the variant HippoRAG 2's
  ablations found weakest (`ng/hipporag.py` fixes that). Second, and bigger: at chunk level the graph can only reorder
  the same few 512-token passages. Moving the graph down to sentences (`ng/factgraph.py`) is what changed the result.
- **The reranker hurt.** A cross-encoder (ms-marco-MiniLM) raised evidence recall slightly but lowered answer accuracy
  on three of four question types on dev; it was dropped.
- **No fuzzy merging.** The fuzzy resolver merged *shave excision* into *curettage and electrodesiccation*;
  `resolver="exact"` everywhere. A wrong merge is worse than a duplicate in medicine.
- **Safety never depends on extraction.** Rules run on the raw report text *and* on SelfGraph's entities; the union is
  used. A missed extraction cannot remove a precaution.
- **Windows.** Text normalised to LF before insert; the evaluator runs with `PYTHONUTF8=1`.

## Data and privacy

The benchmark corpus is downloaded, not shipped (NCCN redistribution rights unconfirmed). The demo patient is
synthetic. Real patient folders live in `data/cases/` (git-ignored) and must be de-identified with consent.

## Licences

Code: MIT. HydraDB: Elastic License 2.0. SelfGraph: Apache-2.0. GraphRAG-Bench: MIT; corpus from NCCN Guidelines
for Patients, not redistributed.
