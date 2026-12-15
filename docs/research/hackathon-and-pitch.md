# Prove the graph where medical facts must join

**The build most likely to win is a three-arm comparison on GraphRAG-Bench's medical subset.** That subset has 2,062 questions over a 175k-word corpus of NCCN patient guidelines, with gold answers and gold evidence. The arms use the same chunks, the same token budget and the same LLM: SelfGraph on HydraDB 0.5.0 as the graph arm, a FAISS vector baseline with and without a reranker, and a hybrid of the two. The benchmark's own answer-correctness scorer sits behind `make eval`. Aim for a clear win on the 509 Complex Reasoning questions at close to vector-RAG query cost, not a win on every question type. In the paper, the best graph methods beat reranked vector RAG by only about 3 points on reasoning and roughly tie it on fact lookup. HippoRAG2, the best of them, did this with about 1,020 prompt tokens per query against vector RAG's 954. One risk has to be settled in the first hour: the benchmark has **no official test split**, which the hackathon rules ask for. The fallback is a MIRAGE task with an official test split (PubMedQA* or BioASQ-Y/N), though a graph win there is far less likely.

The benchmark proves the engine. It does not prove the product. The product demo is a separate rehab evidence graph that links camera-measurable impairments to the app's 29 movements and to GRASP, guideline and Cochrane evidence, with safety rules built in as hard gates. Run against the catalogue, it finds:
- 6 movements with a direct, well-evidenced analogue;
- 18 with only partial support;
- 4 gesture poses with no evidence source;
- 1 exercise, the overhead arm raise, that conflicts with published shoulder-safety guidance;
- several high-value movements missing entirely: reach, hand-to-mouth, wrist extension against gravity, and forearm rotation.

For the pitch, the Indian story is that physiotherapists are scarce, and the ATTEND trial showed that family-led rehab without professional input does not work. NeuroSense should therefore be sold as a way for one therapist to supervise many patients at home. Under CDSCO's July 2026 software guidance the CT screening module is plausibly Class C or D. NeuroSense must not be described as "clinically approved" or "validated".

*Markers used below: **[secondary]** = figure taken from press, vendor, VC or analyst summaries rather than the primary document; **[unverified]** = not checked against the primary text; **[estimate]** = our own calculation or inference, not a published number. The hackathon details (dates, judging split, `make eval`) come from the brief. The research found no public rules page for the event.*

## GraphRAG-Bench medical is the right benchmark, if the organisers accept its split

**GraphRAG-Bench's medical subset is the only public option that has all of the following:** its own text corpus, free-text gold answers, gold evidence sentences, gold "evidence_relations", and published graph-vs-vector numbers for many methods. The corpus is a single 1,052,159-character string (**174,610 words**) of concatenated NCCN patient booklets, with no document boundaries. That makes "identical chunks for both systems" trivial to enforce. The **2,062 questions** break down as **1,098 Fact Retrieval, 509 Complex Reasoning, 289 Contextual Summarize and 166 Creative Generation** ([HF dataset files](https://huggingface.co/datasets/GraphRAG-Bench/GraphRAG-Bench/resolve/main/Datasets/Questions/medical_questions.json); [paper](https://arxiv.org/html/2506.05690)). The official scorer is RAGAS-style answer correctness: **0.75 × LLM-judged statement F1 + 0.25 × embedding similarity**, using `BAAI/bge-large-en-v1.5`, with gpt-4o-mini as the judge in the repo examples ([answer_accuracy.py](https://raw.githubusercontent.com/GraphRAG-Bench/GraphRAG-Benchmark/main/Evaluation/metrics/answer_accuracy.py); [Evaluation README](https://raw.githubusercontent.com/GraphRAG-Bench/GraphRAG-Benchmark/main/Evaluation/README.md)). The code is MIT-licensed. The licence for the NCCN-derived text is unclear, so the team should not redistribute the corpus, only download it in `make data`.

The published numbers set realistic expectations. With a GPT-4o-mini generator, reranked vector RAG scores **64.73 ACC on Fact Retrieval and 58.64 on Complex Reasoning**. HippoRAG2 scores **66.28 and 61.98**, and LightRAG **63.32 and 61.32**. MS-GraphRAG loses everywhere (38.63 Fact) ([Table 2](https://arxiv.org/html/2506.05690)). Graph methods win when the answer requires joining facts held in different chunks, and they lose or tie on single-hop lookups. Two other studies show the same pattern. A systematic RAG-vs-GraphRAG study found that "RAG wins single-hop and detail-oriented queries, while GraphRAG wins multi-hop and comparison/temporal queries" ([arXiv 2502.11371](https://arxiv.org/html/2502.11371v4)). The HippoRAG 2 paper found that most structure-augmented methods underperform strong embedding retrieval ([arXiv 2502.14802](https://arxiv.org/html/2502.14802)). Cost matters as much as accuracy under the hackathon's rules. Prompt tokens per query on the medical set range from **954 (vector RAG) and 1,020 (HippoRAG2) up to 100,310 (LightRAG) and 332,881 (MS-GraphRAG global)** ([paper Figs. 8–9](https://arxiv.org/html/2506.05690)). So the defensible target is HippoRAG2-style personalised PageRank over an entity-passage graph, with the context budget capped to match the vector arm. SelfGraph supports exactly that with `strategy="ppr"`.

**The split is the main risk.** The HF release has a single split named "train", and the paper evaluates on the whole set ([HF dataset card](https://huggingface.co/datasets/GraphRAG-Bench/GraphRAG-Bench)). The best defence is to call the full 2,062-question release the benchmark's evaluation set, because that is how every published number was produced, and to tune on nothing in it. If tuning is unavoidable, carve a fixed-seed 10% dev sample, declare it before any results are seen, and report on the other 90% as well as on the full set. Ask the organisers about this before writing code.

If the organisers insist on an official test split, the fallback is **MIRAGE**:
- **PubMedQA*** has 500 expert-annotated test questions (yes/no/maybe).
- **BioASQ-Y/N** has 618 test questions.
- **MedQA-US** has 1,273 test questions.

All are scored by exact match, which is cheap and objective ([MIRAGE repo](https://github.com/Teddy-XiongGZ/MIRAGE)). The catch is that the MedCorp corpus is enormous (PubMed alone is 23.9M snippets), so the team would have to index a disclosed subset. That deviates from the official setting. MIRAGE also gives graphs little room to win: retrieval did not even help GPT-4 on MedQA-US (83.97 without it, 82.80 with MedRAG) ([arXiv 2402.13178](https://arxiv.org/html/2402.13178)). Two other candidates are ruled out. MedHopQA hides its test answers, so `make eval` cannot score it locally ([NCBI MedHopQA](https://www.ncbi.nlm.nih.gov/research/bionlp/medhopqa)). BioHopR has no document corpus, so "same text for both systems" is impossible ([arXiv 2505.22240](https://arxiv.org/html/2505.22240v2)).

## A same-chunk, same-budget, three-arm eval makes the win believable

Judges will look first at whether the comparison is fair, so the architecture builds fairness in. Both arms share one chunker, one generator, one prompt and one context-token budget. Only the retrieval step differs.

```
medical.json (pinned HF revision)
   └─► shared chunker: selfgraph.extraction.chunk_text(max_tokens=512, overlap=64)
         ├─► Arm V  (vector):   bge-large-en-v1.5 embeddings → FAISS IndexFlatIP → fill budget B
         ├─► Arm V+R (vector + cross-encoder rerank) → fill budget B
         ├─► Arm G  (graph):    SelfGraph insert.text (LLM extraction + schema) → HydraDB 0.5.0
         │                      → retrieve(strategy="ppr", numbered=True, budget_tokens=B, embedder=same bge)
         └─► Arm H  (hybrid):   SelfGraph graph records + vector passages, deduplicated, capped at B
   all arms → same answer LLM, same prompt, temperature fixed → results_{arm}.json (official schema)
   → Evaluation.generation_eval + retrieval_eval (judge cached) → paired bootstrap CIs
   → cost (tokens, $) + latency (p50/p95) + indexing amortisation → results.md
```

There are three reasons for this design. First, **SelfGraph is not a vector store**. Its retrieval seeds entities by BM25 and optionally by an embedder you supply, walks the graph, and returns at most six passages using no more than 60% of the token budget ([SelfGraph retrieval docs](https://github.com/hydra-db/selfgraph/blob/main/docs/retrieval.md); [retrieval.py](https://github.com/hydra-db/selfgraph/blob/main/src/selfgraph/retrieval.py)). Passing the vector arm's embedder into SelfGraph removes the objection that the graph arm "just used a different embedding". Second, **HydraDB OSS has no vector index**: searches of its docs for vector, embedding, knn and hnsw found nothing ([cypher-compat.md](https://github.com/hydra-db/hydradb/blob/main/cypher-compat.md)). So the baseline must be FAISS or numpy over identical chunks. Third, the hybrid arm is insurance. In the systematic study, using both pipelines together improved MultiHop-RAG accuracy by **6.4%** over the best single baseline, while routing between them improved it by 1.1% ([arXiv 2502.11371](https://arxiv.org/html/2502.11371v4)). Graph-plus-passages still runs on HydraDB and SelfGraph, so it qualifies as the team's graph system if the pure graph arm only ties overall.

**Pre-register the headline before any full run.** Commit a `PREREGISTRATION.md` that states:
- the primary metric: official answer-correctness ACC on Complex Reasoning, graph arm vs reranked vector arm;
- the secondary metrics: overall ACC, Fact Retrieval ACC, ROUGE-L, and retrieval Evidence Recall;
- the frozen configuration.

Sample size is the reason to run everything. With roughly 25% of questions where the two systems disagree, a paired comparison on all 509 Complex Reasoning questions has a 95% CI of about **±4.4 points**. On all 1,098 Fact questions it is about **±3.0 points**, and on the full 2,062 about **±2.2 points** **[estimate]**. The published gaps (+3.3 reasoning) sit right at that edge. A 100-question sample (±10 points) could not show any of them. Report paired bootstrap CIs with 10,000 resamples over question IDs, and a Wilcoxon signed-rank test on the continuous ACC scores.

Two "graph doing work" metrics give the judges something a vector index cannot produce. The first is **gold-relation coverage**: the share of the benchmark's `evidence_relations` that exist as edges in the built graph. The second is **second-hop evidence recall** on Complex Reasoning: how often the graph retrieved a gold evidence passage that shares no content words with the question. The `evidence_relations` field is stored as stringified Python lists and needs `ast.literal_eval` to parse ([dataset file](https://huggingface.co/datasets/GraphRAG-Bench/GraphRAG-Bench/resolve/main/Datasets/Questions/medical_questions.json)). Also add a deterministic, LLM-free sanity metric: whether a gold evidence sentence is fuzzy-matched inside the retrieved context. Then `make eval` reports something meaningful even when the judge API is down.

**Cost and latency logging per question:**
- prompt and completion tokens for generation;
- embedding calls;
- wall-clock time for retrieval, generation and end-to-end, excluding judge time;
- one-time indexing tokens and minutes, amortised over the 2,062 questions.

Report p50 and p95 latency at concurrency 1 on a declared fixed random sample (for example, 300 questions), or on everything if time allows. Report dollars per question at the current list prices. Expect the graph arm to cost more to build and about the same per query. Show the amortised break-even honestly rather than hiding indexing cost. HippoRAG 2 publishes indexing input/output tokens, minutes and QA seconds per query in its Table 12, which gives a reporting template ([arXiv 2502.14802](https://arxiv.org/html/2502.14802)).

**Budget estimate [estimate].** The corpus is about 230k tokens. At a 448-token stride that is about 510 chunks. With only the entity and relation extraction passes enabled, that is about 1,000 LLM calls and roughly 1.1M input tokens to build the graph. Each arm needs about 2,000 generation calls. Judging needs about 12k–18k calls across all arms, since the RAGAS-style judge makes 2–3 calls per answer. All of this fits easily in a hackathon budget with a mini-class model. Cache judge outputs keyed by (question id, arm, answer hash) so reruns of `make eval` are cheap and deterministic.

**Use one model across the board for comparability.** Running gpt-4o-mini as both generator and judge reproduces the paper's setup. The first calibration check is that the reranked vector arm lands near Table 2's 64.73 / 58.64. If it doesn't, the pipeline is off and no graph claim should be made yet. If the team prefers its production model, it must be the same model in every arm. The team's own notes say the app's current OpenAI model needs `max_completion_tokens` and rejects a custom temperature. That would rule out temperature 0, so note it in the README.

**What `make eval` should do.** Use these targets:
- `data`: download the dataset at a pinned HF revision and verify its hash;
- `chunks`;
- `index-vector`;
- `index-graph`: by default, restore a committed SelfGraph `export_snapshot()`; with `REBUILD=1`, re-extract;
- `answers`;
- `judge`: cached;
- `report`.

The run writes a single `results.md` with per-type tables, CIs, cost and latency. Ship a `.env.example` listing the required keys. Make is not native on Windows, so test it on a fresh clone inside WSL or a Linux container. Judges will probably run it on Linux or macOS.

## SelfGraph on HydraDB works if you pin versions and avoid its write path

SelfGraph turns text into a versioned knowledge graph. A store only has to implement graph primitives, so the same code runs on HydraDB, Kuzu or SQLite ([SelfGraph README](https://github.com/hydra-db/selfgraph/blob/main/README.md)). The first trap is versioning. **PyPI 0.3.0 (7 Dec 2026) is not the same as `main`.** In 0.3.0 the default store is embedded Kuzu and there is no `SQLiteStore`. `main` adds an auto-started local HydraDB node and `selfgraph migrate` ([v0.3.0 backends.md](https://github.com/hydra-db/selfgraph/blob/v0.3.0/docs/backends.md); [issue #1185](https://github.com/hydra-db/selfgraph/issues/1185)). Two bugs fixed only after 0.3.0 matter on this team's machines:
- CRLF line endings or a BOM created spurious source versions ([#1238](https://github.com/hydra-db/selfgraph/issues/1238)). This hits Windows.
- An LLM reply missing the expected list stored nothing, with no warning ([#1226](https://github.com/hydra-db/selfgraph/issues/1226)).

Pin a recent `main` commit, or stay on 0.3.0 and normalise line endings to LF before every insert.

HydraDB 0.5.0 runs in Docker (`ghcr.io/hydra-db/hydradb:0.5.0`, Bolt on 7687, readiness check at `:9090/readyz`). SelfGraph refuses to connect to anything older ([HydraDB README](https://github.com/hydra-db/hydradb/blob/main/README.md); [SelfGraph v0.3.0 release](https://github.com/hydra-db/selfgraph/releases/tag/v0.3.0)). Three operational facts shape the plan:
- **Writes are serialised across the whole database** through a lease node ([backends.md](https://github.com/hydra-db/selfgraph/blob/main/docs/backends.md)). Parallel ingest processes buy nothing.
- An unreleased fix (#318) shows that a node killed while holding the writer lease can never write again on local storage ([CHANGELOG](https://github.com/hydra-db/hydradb/blob/main/CHANGELOG.md)). Always use `docker stop -t 60`, and keep snapshot backups.
- Open issues report a slow single-edge write path and correctness bugs in multi-hop traversal after deletes ([#343](https://github.com/hydra-db/hydradb/issues/343), [#371](https://github.com/hydra-db/hydradb/issues/371)). Never delete during the benchmark build. Build append-only.

The practical recipe is to extract into Kuzu or SQLite first, which is fast and local, then `export_snapshot()` and `import_snapshot()` into HydraDB for the scored run and the demo. On Windows, put the HydraDB store on a named Docker volume or inside the WSL filesystem, not a Windows bind mount. **[Inference: not tested on the team's machine.]**

**Extraction settings** matter more than the store:
- Medical terms are lowercase multi-word phrases, which SelfGraph's regex and spaCy tiers miss. Use LLM extraction with a schema ([tiers.md](https://github.com/hydra-db/selfgraph/blob/main/docs/tiers.md)).
- Turn off the `preferences` and `decisions` passes. They model agent memory and double the calls.
- Remember the guard that **drops any entity name longer than six words**, along with every relation that names it ([inserting.md](https://github.com/hydra-db/selfgraph/blob/main/docs/inserting.md)). Tell the extractor to use short canonical names.
- **Passages only come back from `insert.text` calls made with a `source_id`.** A graph built with `insert.facts` alone returns no source passages ([retrieval.md](https://github.com/hydra-db/selfgraph/blob/main/docs/retrieval.md)).
- There is no PDF parsing. Convert to text or markdown first.

For explainability, three SelfGraph features cover what the demo needs:
- `retrieve(numbered=True)` returns an `evidence` list of passages and relations that the answer can cite as `[n]`;
- `check_citations` flags uncited or unsupported sentences, checking names and numbers but not meaning;
- `find_path` plus `neighbors_mermaid` draws the join.

The research found **no official SelfGraph or HydraDB hackathon starter kit**. The best reference material to hand a coding agent is `USING-HYDRADB.md`, SelfGraph's `SKILL.md`, and `docs/retrieval.md` ([hydra-db org](https://github.com/hydra-db)). SelfGraph's own `benchmarks/agent` harness compares a document baseline against gold and extracted graphs with a cross-family judge and 95% intervals. It is a useful pattern, but it has published no numbers ([benchmarks/agent README](https://github.com/hydra-db/selfgraph/blob/main/benchmarks/agent/README.md)).

## The rehab evidence graph turns 29 poses into a defensible gap report

The product half of the demo reuses the same pipeline on a different namespace, `rehab`. Its job is to answer: *for this patient's camera-measured impairments, which of our movements are evidence-supported, safe, and measurable, and what is missing?* The schema should follow four layers.

**Impairments as ICF codes.** ICF is free and avoids licence friction. Use b710 joint mobility, b730 power, b735 tone, b760 voluntary movement control, b765 involuntary movements, d440 fine hand use, and d445 hand and arm use ([REHADAT d440](https://www.rehadat-icf.de/en/klassifikation/aktivitaeten-partizipation/d4/d440/); [d445](https://www.rehadat-icf.de/en/klassifikation/aktivitaeten-partizipation/d4/d445/)). The exact WHO titles of the b-codes are **[unverified]**. SNOMED CT is free to use within India but still needs an MLDS Affiliate Licence ([NRCeS FAQ](https://www.nrces.in/faqs)), so add SNOMED IDs only as optional cross-references.

**Camera signals with a confidence tier.** Use three tiers:
- **Screening-grade:** shoulder and elbow angles in one plane. Track-UL found MediaPipe vs Kinovea **ICC 0.97–0.99** in 27 chronic stroke patients, with limits of agreement of roughly ±5–9° ([PMC13160480](https://pmc.ncbi.nlm.nih.gov/articles/PMC13160480/)).
- **Indicative:** wrist, forearm rotation, finger MCP and thumb. Four-finger MCP flexion ICC was only about **0.13–0.21** ([PMC11274637](https://pmc.ncbi.nlm.nih.gov/articles/PMC11274637/)), and thumb abduction r = 0.84 was "not accurate enough" on its own ([PMC11540810](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC11540810/)).
- **Not measurable:** reflexes, tone, anything against resistance, sensation, and pain.

**Movements.** The 29 app IDs, plus GRASP exercises as reference nodes.

**Evidence nodes with strength labels.** For example:
- GRASP RCT: Harris 2009, 103 inpatients ([PubMed 19359633](https://pubmed.ncbi.nlm.nih.gov/19359633/)).
- The Canadian guideline: strong recommendation for repetitive, task-specific, goal-oriented practice, naming GRASP-style self-practice ([CSBPR 2025](https://journals.lww.com/ajpmr/fulltext/9900/canadian_stroke_best_practice_recommendations.785.aspx)).
- Cochrane: moderate-quality evidence for CIMT, mirror therapy, VR and high-dose repetitive task practice, with **no intervention reaching high quality** ([Pollock 2014](https://www.cochranelibrary.com/cdsr/doi/10.1002/14651858.CD010820.pub2/full)). Mirror therapy motor-function SMD is 0.47 ([Thieme 2018](https://pubmed.ncbi.nlm.nih.gov/29993119/)), and telerehab is roughly equal to in-person care at low certainty ([Laver 2020](https://cochranelibrary.com/cdsr/doi/10.1002/14651858.CD010255.pub3/information)).

Use these relations: `MEASURED_BY`, `TARGETS`, `ANALOGUE_OF`, `SUPPORTED_BY`, `CONTRAINDICATED_FOR`, `REQUIRES_CLEARANCE` and `GATED_BY_LEVEL`. Level gates use the GRASP bands: Level 1 = FMA-UE 10–25, Level 2 = 26–45, Level 3 = 46–58 **[secondary; taken from search snippets of the instructor manuals]** ([GRASP Instructor Manual](https://med-fom-neurorehab.sites.olt.ubc.ca/files/2016/08/GRASP-Instructor-Manual-Ver2.pdf)).

**Licensing decides what may be ingested.** NICE content "cannot be used for AI purposes without written permission from NICE supported by a signed licence agreement" ([NICE AI use](https://www.nice.org.uk/reusing-our-content/use-of-our-content-for-ai-purposes)). The GRASP manual carries no licence statement ([GRASP manual](https://strokerecoverybc.ca/wp-content/uploads/2011/11/GRASP_All_3_levels11490.pdf)). The FMA-UE is free only for non-commercial clinical or research use ([gu.se FMA](https://www.gu.se/en/neuroscience-physiology/fugl-meyer-assessment)). So the rehab graph should hold structured facts: exercise names, doses, recommendation strengths, effect sizes and URLs. It should also hold short passages the team writes itself, inserted with `insert.text(source_id=<URL>)` so citations still resolve. It should not hold copied guideline text.

### Gap table: the app's 29 movements against evidence, measurability and safety

Verdicts are our synthesis of the cited sources. "Anchored" means a direct GRASP or FMA-UE analogue plus a screening-grade or good camera signal. "Partial" means an analogue exists but the camera signal is indicative only, or the pose is only an approximation. "Unanchored" means no evidence source, so present it as finger-individuation practice. "Conflict" means it contradicts a published safety rule.

| # | App ID (label) | Closest evidence anchor | Camera measurability | Safety / gating | Verdict |
|---|---|---|---|---|---|
| 1 | open_hand | FMA-UE C mass extension; GRASP Grip Power stresses "focus on opening your hand" | Good (open/closed state) | Forearm supported on table | Anchored |
| 2 | fist | FMA-UE C mass flexion; GRASP Grip Power / squeeze | Good state; fingertips occluded in tight fist | Avoid forceful repeated gripping in high-tone hands **[unverified practice]** | Anchored |
| 3 | half_fist | GRASP squeeze ball (submaximal) | Good state | Safer default than full fist | Anchored |
| 4 | flat_hand | GRASP push-ups with palm flat; Hand and Wrist Stretch | Good | None specific | Anchored |
| 5 | elbow_flex | GRASP Elbow Exercises; FMA-UE A-II elbow flexion | Screening-grade (Track-UL) | Forearm on table, palm up | Anchored |
| 6 | shoulder_abduct (Shoulder Lift) | GRASP Arm to the Side; FMA-UE A-IV abduction 0–90° | Screening-grade in frontal view; shoulder-hike detection poor (F1 0.50–0.55) | **Cap at shoulder height**; block if subluxation, shoulder pain or flaccid arm | Anchored, with cap |
| 7 | point | GRASP Finger Power (isolated finger) | Indicative (MCP weakest) | None | Partial |
| 8 | index_only | Same as point | Indicative | None | Partial, duplicate of point |
| 9 | number_one | Same as point | Indicative | None | Partial, duplicate of point |
| 10 | number_two | Finger individuation | Indicative | None | Partial |
| 11 | number_three | Finger individuation | Indicative | None | Partial |
| 12 | number_four | Finger individuation (thumb isolation) | Indicative | None | Partial |
| 13 | number_five | Same as open_hand / spread | Good | None | Partial, duplicate of open_hand |
| 14 | spread_wide | Opening phase; finger abduction | Good state, indicative angles | None | Partial |
| 15 | relaxed_spread | Low-effort mass extension | Good state | Good for fatigue or high-tone days | Partial |
| 16 | pinch | FMA-UE C pincer grasp; GRASP pegs, paper clips, sticks | Shape partial; "against a tug" not measurable | None | Partial; add an object task |
| 17 | pinch_wide | Pinch variant; GRASP pegs | Shape partial | None | Partial |
| 18 | ok_sign | Opposition, close to FMA-UE pincer | Shape partial; thumb indicative | None | Partial |
| 19 | tripod_grasp | GRASP "The Twist" putty with thumb, index and middle | Shape partial | None | Partial |
| 20 | lateral_pinch | FMA-UE C thumb adduction (paper between thumb and 2nd MCP) | Thumb indicative (r = 0.84) | None | Partial; add a "hold a key" task |
| 21 | claw | FMA-UE C hook grasp (PIP/DIP flexed, MCP extended) | MCP angles weakest | Do not confuse with spastic claw posture | Partial |
| 22 | thumb_out | Thumb radial abduction | Indicative (r = 0.84) | None | Partial |
| 23 | stop_hand | Wrist extension with open palm; GRASP Hand and Wrist Stretch | Wrist angle fair; needs a side view | Pain-free range only | Partial |
| 24 | wrist_circle | FMA-UE B circumduction (an assessment item); GRASP uses **extension against gravity**, not circles | Wrist agreement worst in moderate or severe stroke | Forearm supported | Partial; add wrist extension |
| 25 | thumbs_up | None found | Shape detectable | None | Unanchored |
| 26 | peace_sign | None found | Shape detectable | None | Unanchored |
| 27 | shaka | None found | Shape detectable | None | Unanchored |
| 28 | rock_on | None found | Shape detectable | None | Unanchored |
| 29 | arm_raise ("Raise your arm straight up overhead!") | Only as FMA-UE A-IV flexion 90–180°, a high-function assessment item | Flexion toward the camera is a depth problem in frontal view; low confidence | **GRASP never goes above shoulder height**; CSBPR: no passive movement beyond 90° | **Conflict**: cap by default, overhead only for FMA ≥46 with therapist clearance |

Sources for the table: [GRASP manual](https://strokerecoverybc.ca/wp-content/uploads/2011/11/GRASP_All_3_levels11490.pdf); [FMA-UE protocol](https://www.gu.se/sites/default/files/2024-01/FM-UE%20eng%2024-01-17%20PROTOCOL.pdf); [Track-UL](https://pmc.ncbi.nlm.nih.gov/articles/PMC13160480/); [Pavlikov et al. compensation thresholds](https://www.mdpi.com/1424-8220/26/16/5054); [ESOC 2026 wrist finding [secondary]](https://academic.oup.com/esj/article/11/Supplement_1/i320/8669101); [CSBPR shoulder](https://www.strokebestpractices.ca/recommendations/stroke-rehabilitation-delivery/2-shoulder-pain-and-complex-regional-pain-syndrome). App labels and prompt text come from the repo's `website/src/config/gestures.ts`.

The table shows a catalogue that is **heavy on static hand shapes and light on what guidelines actually endorse**: repetitive, *task-specific* movement, with the wrist and forearm working against gravity. Five IDs reduce to two movements (point, index_only, number_one; number_five, open_hand). Four poses have no evidence base. The movements below are the gaps to fill first, ranked by evidence strength and camera feasibility.

| Priority | Missing movement | Evidence anchor | Camera feasibility |
|---|---|---|---|
| P1 | Forward reach to a target below shoulder height | GRASP "Waiter"; Track-UL task; CSBPR task-specific practice | Screening-grade (Track-UL) |
| P1 | Hand-to-mouth | Track-UL task; ARAT gross-movement items | Screening-grade |
| P1 | Shoulder flexion to the front, to shoulder height (the default replacement for arm_raise) | GRASP "Arm to the Front"; FMA-UE A-III 0–90° | Good in side view; low confidence in frontal view |
| P1 | Wrist extension against gravity, forearm supported | GRASP Wrist Parts 1–2; FMA-UE B stability at 15° | Fair with a lateral view |
| P1 | Functional grasp-and-release with an object (cup, peg, key) | CSBPR strong recommendation for task-specific practice; GRASP fine-motor section | Completion and timing only: the model card puts hands holding occluding objects out of scope |
| P2 | Forearm pronation/supination | FMA-UE A-III / A-IV | Fair, binary full vs limited only |
| P2 | Hand-to-head (top of head) | Track-UL; ARAT | Screening-grade; shoulder-gated |
| P2 | Timed finger-to-nose (5 reps per side) | FMA-UE D (time vs unaffected side) | Timing good; tremor and dysmetria grading unvalidated |
| P2 | Mirror-therapy mode and action-observation demo | NICE "consider" mirror therapy as an adjunct; Cochrane SMD 0.47; action observation SMD 0.39 (low certainty) | An app feature, not a scored movement |
| P2 | Bilateral tasks | CSBPR bilateral training; CAHAI construct | Partial |
| P3 | Shoulder shrug, trunk twist, weight-bearing table push | GRASP stretch and strength sections | Unscored or guided only (shoulder elevation F1 about 0.5) |

Sources: [Track-UL](https://pmc.ncbi.nlm.nih.gov/articles/PMC13160480/); [GRASP manual](https://strokerecoverybc.ca/wp-content/uploads/2011/11/GRASP_All_3_levels11490.pdf); [CSBPR 2025](https://journals.lww.com/ajpmr/fulltext/9900/canadian_stroke_best_practice_recommendations.785.aspx); [NICE mirror therapy review](https://www.nice.org.uk/guidance/ng236/evidence/q-mirror-therapy-pdf-474910116413); [Cochrane mirror therapy](https://pubmed.ncbi.nlm.nih.gov/29993119/); [action observation](https://pmc.ncbi.nlm.nih.gov/articles/PMC9354942/); [MediaPipe model card](https://huggingface.co/litert-community/MediaPipe-HandLandmarker-Full).

Two cautions belong in the gap report itself. **No published study reproduces FMA-UE item scores from plain RGB MediaPipe video.** The only full automation used a depth sensor ([PMC9599696](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC9599696/)). The app should report kinematics (range, smoothness, timing, compensation flags) rather than scale scores. Also, **only 13 of 27 home videos (48%) were usable** in Track-UL, so camera-framing checks are part of the measurement, not polish.

## Safety rules belong in the graph as hard gates

Safety rules should be graph edges that remove movements before the LLM sees them. A prompt instruction is not enough. The rules below are sourced unless marked as inferred.

| Rule | Trigger | App action | Source |
|---|---|---|---|
| Emergency stop | New face droop, arm or leg weakness, speech change, vision loss, balance loss, severe headache, new confusion | End the session, show emergency-call instruction | **[Inferred]** standard BE-FAST practice; source the exact wording before shipping |
| Chest pain | Any chest pain during activity | Stop, advise medical evaluation | [AHA News 2025](https://www.heart.org/en/news/2025/10/24/want-to-prevent-another-stroke-start-moving-safely) |
| Dizziness | User reports dizziness | Stop, rest 1 minute; if it persists, skip the exercise | [GRASP manual](https://strokerecoverybc.ca/wp-content/uploads/2011/11/GRASP_All_3_levels11490.pdf) |
| Pain or fatigue | Pain stops exercise; fatigue limits other therapy | Stop, rest 30 s, drop the weight or reps; notify the therapist | GRASP manual |
| Shoulder height cap | Any shoulder movement | Cap active elevation at shoulder height by default | GRASP manual |
| No passive >90° | Assisted or passive shoulder movement | Never prompt passive movement beyond 90° flexion or abduction | [CSBPR 2025 (strong)](https://www.strokebestpractices.ca/recommendations/stroke-rehabilitation-delivery/2-shoulder-pain-and-complex-regional-pain-syndrome) |
| Shoulder clearance | Subluxation, flaccid arm, hemiplegic shoulder pain, or CRPS signs | Block shoulder movements unless a PT or OT has cleared them; hand-only poses with forearm supported | [TACLS quick reference](https://www.heartandstroke.ca/-/media/1-stroke-best-practices/resources/tacls-quick/taclsquickreference-careofue-may4.ashx?rev=a45787d1ac55422ca259909ce8c35d2d) |
| Never pull the arm | Caregiver-assisted sessions | Caregiver instruction screen | [stroke.org](https://www.stroke.org/en/about-stroke/effects-of-stroke/physical-effects/managing-pain/shoulder-pain); [NHS Fife](https://www.nhsfife.org/media/x3qyrcvn/how-to-look-after-your-arm-following-a-stroke.pdf) |
| Not hyperacute | Within roughly the first 24–48 h, or medically unstable | No app sessions without clinician sign-off | **[Inferred]** from AVERT: very early, high-dose mobilisation gave fewer favourable outcomes (46% vs 50%) ([Lancet 2015](https://www.thelancet.com/journals/lancet/article/PIIS0140-6736(15)60690-0/fulltext)) |
| No "more is better" | Dose targets | Use dose ranges (GRASP: 60 min/day, split allowed) with fatigue-based adjustment | Lang 2016 found no dose-response ([PubMed 27447365](https://pubmed.ncbi.nlm.nih.gov/27447365/)) |
| Assisted movement is not credited | A second pose, a third hand, or a hand not attached to the patient's wrist | Pause scoring or tag the session "assisted" | **[Inferred heuristic]**: no validated video method exists ([PMC3652035](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC3652035/)) |
| Ignore change below the MDC | Progress reports | Don't report elbow change below about 15° as improvement | Track-UL MDC up to 14.77° |
| Out-of-distribution hands | Splint, glove, bandage, missing digits, heavy henna | Show "unreliable, defer to clinician"; don't score | [MediaPipe model card](https://huggingface.co/litert-community/MediaPipe-HandLandmarker-Full) |
| Sensory loss, neglect, cognitive impairment | Profile flags | Supervised use by a trained caregiver; no weights or hot or sharp objects | **[Inferred]**: no sourced rule found |
| LLM assistant | Any question | Answer only from cited context, run `check_citations`, refuse patient-specific prescriptions, return "not in corpus" when `reason` is set, send no identifiers to the API | [SelfGraph retrieval](https://github.com/hydra-db/selfgraph/blob/main/docs/retrieval.md); CDSCO names hallucination as a risk ([Nishith Desai](https://www.nishithdesai.com/research-and-articles/hotline/pharma-healthcare-update/from-code-to-compliance-decoding-indias-medical-device-software-guidance-15623)) |

No sourced numeric blood-pressure or heart-rate thresholds for home upper-limb exercise were found. The AHA 2014 statement calls for individualised prescription and pre-participation screening ([AHA commentary](https://professional.heart.org/en/science-news/physical-activity-and-exercise-recommendations-for-stroke-survivors/commentary)). Leave numeric vitals rules out rather than invent them.

## Forty-eight hours, sequenced so the benchmark is frozen by hour 16

The plan assumes three or four people: **A** (graph and infrastructure), **B** (eval and baseline), **C** (rehab graph and NeuroSense integration), **D** (pitch and go-to-market; can be merged with C in a team of three). The hackathon starts today, 13 December. The first block is the most important one.

| Hours | A: graph / infra | B: eval / baseline | C: rehab graph / product | D: pitch / GTM |
|---|---|---|---|---|
| 0–2 | Start HydraDB 0.5.0 in Docker; pin SelfGraph; run a one-chunk LLM extraction smoke test | Ask the organisers the split, HydraDB, LLM and runtime questions (see the questions section). Download GraphRAG-Bench at a pinned revision and verify the counts | Draft the rehab schema (ICF impairments, camera signals, movements, evidence, safety) | Collect GTM and regulatory figures from this report into a claims sheet |
| 2–6 | Ingest the medical corpus into Kuzu or SQLite with LLM extraction (entities and relations passes only); log warnings | Shared chunker, FAISS arm, reranker arm, answer prompt; 50-question end-to-end dry run through the official `generation_eval` with judge caching | Write paraphrased fact passages with URLs (GRASP, CSBPR, Cochrane, trials) | Draft the deck: problem, ATTEND, therapist leverage |
| 6–12 | Snapshot, then import into HydraDB; wire up `retrieve(ppr, numbered)` and the hybrid arm | Calibrate: the reranked vector arm should land near 64.7 / 58.6 on the declared dev sample | Ingest the rehab namespace; build the gap-report query and the safety-gate filter | Competitor and buyer slides |
| 12–16 | Tune depth, k, budget and embedder seeds **on the dev sample only**. **Freeze the configuration at hour 16** and commit the pre-registration | Build bootstrap CIs, cost and latency logging, and the `results.md` template | `find_path` → Mermaid view; patient-profile → gated movement list | Sleep shift |
| 16–24 | Full runs of all arms on all 2,062 questions (graph) | Full runs (vector arms), judging, and a concurrency-1 latency sample | Sleep shift, then UI | Sleep shift |
| 24–30 | Gold-relation coverage and second-hop evidence-recall metrics | Per-type tables, failure analysis, 3 worked examples where the graph wins and 1 where it loses | Integrate into the NeuroSense assistant: answer, graph path and sources | Regulatory and security slide; institution one-pager |
| 30–38 | Committed snapshot so `make eval` runs without rebuilding; `REBUILD=1` path | Fresh-clone test of `make eval` in WSL or Linux; README and run time | Gap-report page: 29 movements, verdicts, missing movements | Write the demo script; first rehearsal |
| 38–44 | Bug fixes only | Final numbers locked into the deck | Record a backup demo video | Rehearse twice and time the Q&A |
| 44–48 | Buffer, tag the release, submit | | | |

**The demo should run four minutes in four beats.** First, the results table: per-type ACC with CIs, cost per question, and p50/p95 latency, then a live `make eval` against cached artefacts. Second, one Complex Reasoning question where the vector arm misses the second evidence passage and the graph's `find_path` shows the join. Third, the rehab graph: a profile such as "moderate impairment (FMA 26–45 band), shoulder pain, partial hand opening" returns only the gated movements, each with an evidence citation and a camera-confidence tier, and shows arm_raise being blocked. Fourth, the gap report: which of the 29 movements are anchored, which are duplicates, and the five P1 movements to build next. Say plainly that the benchmark corpus is oncology guidelines, not stroke rehab, because judges will notice. The point is that the same engine, proven on a public medical benchmark, is what powers the rehab graph.

## India: sell a way for one therapist to supervise many patients, not an app that replaces physios

The market case for the go-to-market half of the score rests on a few figures:
- **Burden.** GBD 2021 puts India at about **1.25 million new strokes a year and 9.4 million people living after stroke**, roughly 10% of the global burden **[secondary: press reporting of the Lancet Neurology paper]** ([Down To Earth](https://www.downtoearth.org.in/amp/story/health/global-stroke-rates-climb-india-faces-51-spike-in-cases-over-30-years-lancet)).
- **Arm recovery.** An Indian study cites an international estimate that only about 50% of survivors regain arm movement ([PMC9187400](https://pmc.ncbi.nlm.nih.gov/articles/PMC9187400)). That implies **roughly 4–5 million Indians with lasting upper-limb impairment [estimate]**.
- **Workforce.** India has about **52,000 practising physiotherapists, or 0.36 per 10,000 people** ([World Physiotherapy](https://www.world.physio/membership/india)). A VC blog gives 0.6 per 10,000 **[secondary; conflicting]** ([Chiratae](https://www.chiratae.com/the-untapped-potential-why-indias-physiotherapy-revolution-is-just-beginning/)). The government says no official count exists ([Lok Sabha answer](https://eparlib.sansad.in/bitstream/123456789/960667/1/AU4341.pdf)). Over 70% of physios work in cities **[secondary]** ([The South First](https://thesouthfirst.com/health/saved-from-death-left-without-a-way-back-indias-physiotherapy-gap/)).
- **Prices.** A home physio visit costs **Rs 800–900 per session in metros** ([1mg](https://www.1mg.com/labs/test/physiotherapy-home-1-session-36976/gurgaon/price); [ManipalCigna](https://www.manipalcigna.com/cost-of-treatment/physiotherapy-cost-in-india)). At three visits a week that is roughly Rs 10,000 a month out of pocket **[estimate]**.
- **Who pays.** PM-JAY stroke claims centre on acute packages, and rehabilitation costs fall on families ([ICMR-NCDIR/NHA](https://ncdirindia.org/All_Reports/Stroke/POSC_ABPM_JAY.pdf)).

**ATTEND is the key argument.** It enrolled 1,250 patients at 14 Indian hospitals. Family-led rehab after training left **47% dead or dependent at 6 months in both arms** (OR 0.98), and the authors advised against shifting rehab to families ([Lancet 2017](https://www.thelancet.com/journals/lancet/article/PIIS0140-6736(17)31447-2/abstract)). The fair conclusion is that NeuroSense keeps a qualified therapist in the loop remotely and adds objective movement data and evidence-linked prescribing. That is the next thing to test after ATTEND. It does not follow that NeuroSense would beat ATTEND's outcomes.

**The competitive gap is real but narrow.** Indian digital physio is mostly musculoskeletal (MSK), for example FlexifyMe with an INR 20 crore pre-Series A in 2025 ([Inc42](https://inc42.com/buzz/healthtech-startup-flexifyme-bags-inr-20-cr-from-ivycap-ventures-others/)). Indian stroke players are hardware-first: Rymo robotics with a Rs 10 crore+ seed ([BioSpectrum](https://www.biospectrumindia.com/public/news/16/27528/rymo-raises-rs-10-cr-seed-funding-led-by-ian-angel-fund.html)), and Rehabveda's EEG-glove system ([YourStory](https://yourstory.com/2026/08/stroke-recovery-movement-device)). Globally, Sword agreed to buy the camera-based MSK company Kaia for **$285 million** in January 2026 ([Fierce Healthcare](https://www.fiercehealthcare.com/ai-and-machine-learning/sword-health-buys-kaia-health-285m-deal-expand-its-footprint-us-germany)). That shows camera tracking has value, and that the incumbents are focused on US and EU payers. The research found **no Indian player offering webcam-only stroke upper-limb tele-rehab with a therapist dashboard**, and no rehab company with an evidence-linking graph.

**Market sizing should be bottom-up.** Analyst figures conflict by 2x or more. India tele-rehab is put at $255M in 2024 by MRFR, while Grand View projects $529M by 2033 **[secondary, analyst]** ([MRFR](https://marketresearchfuture.com/reports/india-telerehabilitation-market-51948); [Grand View](https://www.grandviewresearch.com/horizon/outlook/telerehabilitation-market/india)). A bottom-up estimate is easier to defend. Take 4–5 million impaired survivors, 1% penetration and Rs 12,000 a year: that gives about **Rs 50–60 crore a year [estimate]**.

**Likely first buyers**, all **[inference]**:
- private hospital neuro and stroke units, using NeuroSense to keep care going after discharge;
- physio and rehab chains that want more patients per therapist;
- home-care providers;
- paying families in metro cities.

PM-JAY and ABDM-linked public channels are a longer-term route that needs evidence and a reimbursement package that does not exist today.

## The institution will ask about regulatory class, integration and data security

**Regulation.** CDSCO's final *Guidance Document on Medical Device Software* (CDSCO/MD/GD/MDSW/01/2026, circular of **21 July 2026**) adds no new pathway. It classes software with a medical purpose from A to D under MDR 2017. It **excludes** software for general wellness, education or pure storage, and decides exclusion "function-specific rather than product-specific" ([Nishith Desai, 3 Aug 2026](https://www.nishithdesai.com/research-and-articles/hotline/pharma-healthcare-update/from-code-to-compliance-decoding-indias-medical-device-software-guidance-15623); [CDSCO PDF](https://www.cdsco.gov.in/opencms/export/sites/CDSCO_WEB/Pdf-documents/Guidance-document-on-Medical-Device-Software-under-MDR-2017.pdf)). The reported classification matrix is **[secondary; unverified against the scanned PDF]** ([Evysaif](https://evysaif.com/blog/cdsco-medical-device-software-guidance/)):
- "treat or diagnose": D for critical, C for serious, B for non-serious situations;
- "drives clinical management": C, B, A;
- "informs clinical management": B, A, A.

Per module, our reading is **[inference]**:
- **CT stroke screening** is in scope and plausibly **Class D** for a diagnostic claim or **Class C** for a triage claim. It cannot lawfully be marketed for clinical use before licensing.
- **Webcam rehab scoring** is excluded or Class A/B, depending on the claim wording.
- **The LLM assistant** is arguably excluded if it is education-only.
- **PostgreSQL storage** is excluded.

The guidance also expects validation on representative Indian populations, an algorithm change protocol, and an SBOM, and it names hallucination as an AI risk.

**Data protection.** The DPDP Rules 2025 phase in, with the substantive obligations applying from **14 May 2027**: notice and consent, security safeguards, breach reporting, data-subject rights and cross-border rules ([Shardul Amarchand](https://www.amsshardul.com/insight/enforcement-of-the-dpdp-act-and-notification-of-the-dpdp-rules/)). The detailed breach report to the Board is due within 72 hours **[secondary: vendor guides]** ([Scrut](https://www.scrut.io/post/dpdp-rules)). In a hospital deployment the hospital is usually the data fiduciary and NeuroSense its processor, so expect these duties to flow down through the contract.

**Security.** The CERT-In Directions require listed incidents to be reported **within 6 hours**, logs to be kept for 180 days, and clocks to be synced to NIC/NPL ([Bitscore](https://www.bitscore.in/resources/cert-in-directions-six-hour-incident-reporting)).

**ABDM integration** follows this sequence: sandbox → milestones M1–M3 on V3 APIs → a WASA by an STQC- or CERT-In-empanelled auditor → Health Tech Committee approval **[secondary: vendor blog]** ([Astra Security](https://www.getastra.com/blog/compliance/abdm-sandbox/)). Records must be FHIR R4 bundles that conform to the NRCeS profiles. ABHA coverage is **94.87 crore IDs as of July 2026** ([PIB](https://www.pib.gov.in/PressReleasePage.aspx?PRID=2288848&reg=48&lang=2)). The hospital's IT team will flag that NeuroSense accepts image slices, not DICOM from PACS.

**Ethics.** The ICMR AI ethics guidelines (2023) govern any validation study. Consent must let patients refuse AI ([ICMR](https://www.icmr.gov.in/ethical-guidelines-for-application-of-artificial-intelligence-in-biomedical-research-and-healthcare); [K&S Partners](https://ksandk.com/newsletter/icmr-releases-ethical-guidelines-for-ai-in-healthcare-and-biomedical-research/)).

**Foreign LLM APIs.** DPDP section 16 allows cross-border transfers unless a country is restricted, and no restricted list had been notified as of mid-2026 **[secondary]**. Institutions will still expect one of these options **[inference]**:
- no identifiers sent to the OpenAI API;
- an Indian-region deployment;
- a self-hosted model for anything that touches records.

The resulting pitch to the institution is to lead with the rehab module. It carries the lowest regulatory class, has evidence anchors, and webcam video can stay on the device if the build really keeps it in the browser. The CT classifier should be offered as a **research collaboration**: an IEC-approved retrospective validation on the institution's own scans, which CDSCO now expects anyway. Bring a security pack: a CERT-In incident SOP, India-hosted logs, a WASA plan, an ISO 27001 roadmap, encryption, role-based access and an SBOM.

### Claims that are safe to make and claims to avoid

| Safe to say (if true in the build) | Avoid |
|---|---|
| "On GraphRAG-Bench medical (2,062 questions, official scorer, same chunks, LLM and budget), our graph scored X vs Y on Complex Reasoning, 95% CI [a, b], at Z tokens per query." | "Graph RAG beats vector RAG", without question-type and CI qualifiers |
| "Every answer shows its graph path and numbered source passages, and citations are checked automatically." | "Hallucination-free" (`check_citations` checks names and numbers, not meaning) |
| "Published studies show webcam shoulder and elbow angles agree with marker-based video (ICC 0.97–0.99 in chronic stroke)." | "NeuroSense measures Fugl-Meyer / ARAT scores" or "clinical-grade measurement" |
| "Our exercises are mapped to GRASP, a home programme with an RCT that the Canadian guideline names." | "Clinically approved", "clinically validated", "CDSCO-approved", "FDA-cleared" |
| "CT screening is a research prototype, not for clinical decision-making." | "Detects" or "diagnoses stroke" |
| "ATTEND showed family-only rehab doesn't work; we keep a therapist in the loop." | "Replaces physiotherapists" or "will beat ATTEND outcomes" |
| "About 9.4M Indians live after stroke (GBD 2021, as reported); there are about 52k physios." | Analyst market sizes stated as fact; "80% have arm impairment" (unsourced) |
| "Webcam video is processed in the browser and never uploaded" (only if verified) | "More repetitions means faster recovery" (Lang 2016 found no dose-response) |
| "Built on HydraDB and SelfGraph; vector baseline on FAISS over identical chunks" | "HydraDB does vector search" (the OSS version does not) |
| "Unreliable on splints, gloves or missing digits; we flag and defer" | "Works equally on every hand" (no stroke-hand fairness data exists) |
| | "Uses NICE guidance" as ingested content (AI use needs a NICE licence) |

### Open questions for the organisers

| Question | Why it matters |
|---|---|
| Does GraphRAG-Bench's single released split count as the "official test split"? Is a declared dev/test carve acceptable? | Decides between the primary benchmark and the MIRAGE fallback |
| Does "HydraDB" mean the OSS graph DB (0.5.0) or the hosted HydraDB Cloud API? | The Cloud API has semantic plus graph recall built in; the OSS version has no vector index |
| Which LLMs are allowed or credited? Must the judge differ from the generator? | Same-LLM rule; reproducing Table 2 needs gpt-4o-mini |
| Must `make eval` rebuild the graph from scratch, or may it restore a committed snapshot? Is there a runtime limit? Will judges supply API keys? | Indexing cost and the reproducibility design |
| How are cost and latency scored: per query, amortised indexing, which concurrency? | Determines what the headline table shows |
| May the graph arm include passage retrieval (the hybrid arm)? | Whether the hybrid counts as "graph RAG" |
| Must the benchmark match the medical track's theme, or is general medical QA acceptable? | NCCN oncology vs stroke rehab |
| May the NCCN-derived corpus be downloaded at eval time but not redistributed? | Data licence |

### Open questions for the institution

| Question | Why it matters |
|---|---|
| Which module matters most to you: CT triage research, home rehab continuity after discharge, or the clinician evidence assistant? | Regulatory class and pilot design differ completely |
| Could a retrospective, IEC-approved CT validation run on your DICOM/PACS data, and with what consent or waiver? | CDSCO expects Indian validation; ICMR consent rules |
| Where must data be hosted (on-premise, Indian cloud region, MeitY-empanelled), and what is your policy on foreign LLM APIs? | DPDP cross-border rules, LLM architecture |
| Will you be the data fiduciary, with NeuroSense as processor? What breach-notice window do you need from vendors? | DPDP contract flow-down; 72-hour Board deadline |
| Is integration through your ABDM-certified HIS acceptable, or must we become an HIP/HIU ourselves? | Months of WASA and HTC work vs a FHIR or HL7 plug-in |
| What procurement security evidence do you require (ISO 27001, WASA or VAPT by an empanelled auditor, SBOM)? | Budget and timeline |
| Which patient group would a rehab pilot target (inpatients or after discharge, GRASP-level bands), and who supervises? | Safety gating, therapist time, outcome measures |
| Which outcome measures do your therapists already use (FMA-UE, ARAT, BBT)? | Defines the pilot endpoint; FMA-UE commercial use needs permission |
| Which languages must patient-facing content support? | Hindi and other regional-language content; FMA-UE has Hindi and Urdu protocols |

## Conclusion

The bar for "beats vector RAG" is lower than it sounds, and less flattering than teams usually claim. On real medical text, the best published graph methods gain about 3 points, and only on questions that join facts held in different chunks, and only when their context budget is kept close to vector RAG's. A team that pre-registers that narrow claim and then meets it with CIs, cost and latency will look more credible than one claiming a sweeping win. The hybrid arm and the gold-relation coverage metric give the team a fallback story that is still honest if the pure graph arm only ties.

The more lasting result is what the evidence graph says about NeuroSense itself. The catalogue grew from what MediaPipe can recognise (hand shapes) rather than from what the guidelines prescribe: task-specific reaching, wrist work against gravity, and functional grasp. Its one overhead exercise contradicts published shoulder-safety guidance. The graph makes that visible, and the same mismatch is what an Indian institution's physiotherapists would notice first. Fixing the P1 gaps and capping arm_raise before the hospital meeting turns the hackathon artefact into the strongest evidence that NeuroSense is built the way clinicians would build it.
