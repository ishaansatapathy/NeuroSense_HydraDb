# Graph RAG win playbook: beating a strong vector RAG baseline on GraphRAG-Bench medical (researched 14 Dec 2026)

Scope note: this builds on `research_notes/Graph RAG rehab hackathon and pitch/benchmark_and_methods.md` (paper Table 2/6, HippoRAG 2 Table 2/12, MIRAGE, MedHopQA, eval metric definition) and `selfgraph_hydradb.md` (SelfGraph/HydraDB API, limits). Those numbers are not repeated here except where needed for comparison. Everything below is new: the 2026 leaderboard state, newer methods, HippoRAG 2 ablations, routing/fusion, evaluator bugs, and the latest SelfGraph/HydraDB issues (checked via `gh` on 14 Dec 2026).

Team's current numbers, for reference: vector arm (FAISS + bge-base, 512-token chunks, 2,000-token context, gpt-4o-mini) Fact 64.7 / Complex 66.5 / Summarize 88.5 / Creative 47.1; HippoRAG-2-style PPR arm at parity on evidence recall.

## 1. What GraphRAG-Bench medical results (paper + 2026 leaderboard + follow-up papers) say per question type

### Takeaway
On the published leaderboard (all gpt-4o-mini generator), the strongest medical entries are FalkorDB GraphRAG-SDK (avg 76.87), G-reasoner (73.30) and AutoPrunedRetriever (avg 65.7–67.0). Most graph methods beat "RAG w/ rerank" (62.43 avg) by only 1–3 points. The decisive fact for this team: **your vector arm already beats every published per-type number except FalkorDB's on Complex Reasoning (66.5 vs HippoRAG2 62.0, APR 70.7, PathRAG 67.8, FalkorDB 76.47) and beats all of them on Summarize (88.5 vs best 82.29)**. Your baseline is stronger than the leaderboard's "RAG w/ rerank", so the published graph margins do not transfer automatically. Creative (47.1, far below the published 60.6 for RAG w/ rerank) is anomalous and is the most likely place where an evaluator or prompt artifact is hiding (see Q7).

### Cited Findings
**Leaderboard averages (mean of 4 type ACCs), as reproduced by FalkorDB, Aug 2026, not re-run by them**
- Medical / Novel: GraphRAG-SDK (FalkorDB) 76.87 / 66.09; AutoPrunedRetriever-llm 67.00 / 63.72; G-reasoner 73.30 / 58.94; HippoRAG2 64.85 / 56.48; Fast-GraphRAG 64.12 / 52.02; LightRAG 62.59 / 45.09; RAG w/ rerank 62.43 / 48.35; RAG w/o rerank 61.00 / 47.93; HippoRAG 59.08 / 44.75; StructRAG 58.56; RAPTOR 57.10; Lazy-GraphRAG 56.89; KGP 56.33; KET-RAG 47.05; MS-GraphRAG local 45.16; MS-GraphRAG global 28.56 — [FalkorDB benchmark page](https://docs.falkordb.com/graphrag/benchmark)
- FalkorDB GraphRAG-SDK 1.3.0 medical per type: Fact 74.50 / Complex 76.47 / Summarize 82.29 / Creative 74.21 — [FalkorDB accuracy page](https://docs.falkordb.com/graphrag/graphrag-accuracy-benchmark)
- FalkorDB setup: gpt-4o-mini for both extraction and generation, **temperature 0.7**; one graph per corpus document; hand-written ontology (8–10 entity types, 13 relation types), which they say was designed without reading the questions or evidence; `SentenceTokenCapChunking` (512 tokens, 2-sentence overlap); `MultiPathRetrieval` with chunk_top_k 15, rel_top_k 15, max_entities 30, max_relationships 20, keyword_limit 10; text-embedding-3-large at 1024 dimensions; **text-to-Cypher enabled, producing 22% of medical answers**. Judge: gpt-4o-mini plus bge-large, temperature 0, seed 42, unmodified `generation_eval.py`. **Judge-failed samples were skipped: 2,053 of 2,062 medical answers were scored.** Self-reported by a vendor and not independently reproduced — [FalkorDB accuracy page](https://docs.falkordb.com/graphrag/graphrag-accuracy-benchmark)
- AutoPrunedRetriever (APR, arXiv 2602.04926 v2), medical Table 2: APR Fact 61.6 / Complex **70.7** / Summarize 67.6 / Creative 62.9 / avg 65.7, at 1,222 average prompt tokens. HippoRAG2 66.3 / 62.0 / 63.1 / 68.1 (1,020 tokens). Fast-GraphRAG 60.9 / 61.7 / 67.9 / 65.9. RAG w/ rerank 64.7 / 58.6 / 65.8 / 60.6 (954 tokens). Table 1, medical Complex Reasoning only: **PathRAG 0.678 at 28k input tokens**, G-reasoner 0.575 at 5.1k. HippoRAG2 and LightRAG rows are copied from the published benchmark — [arXiv 2602.04926v2](https://arxiv.org/html/2602.04926v2)
- G-reasoner (ICLR 2026, arXiv 2509.24276), medical ACC averages: **no retrieval (gpt-4o-mini closed-book) 67.1**; BM25 68.7; ColBERTv2 71.8; Qwen3-Emb-8B 70.4; RAPTOR 57.1; MS-GraphRAG 45.2; LightRAG 63.9; HippoRAG 59.1; HippoRAG 2 64.9; GFM-RAG 72.2; G-reasoner 73.3. Medical recall: BM25 87.9, ColBERTv2 89.5, Qwen3-Emb 92.7, HippoRAG 2 73.6, GFM-RAG 82.2, G-reasoner 93.8 — [arXiv 2509.24276v3](https://arxiv.org/html/2509.24276v3)
- LinearRAG (ICLR 2026, arXiv 2510.10114), medical GPT-Acc: dense top-1 48.01, top-3 59.07, top-5 61.68; LightRAG 54.36; HippoRAG 55.04; GFM-RAG 56.07; RAPTOR 55.75; KGP 54.22; G-retriever 50.36; E2GraphRAG 58.00; HippoRAG2 60.77; **LinearRAG 63.72**; closed-book gpt-4o-mini 42.10 — [arXiv 2510.10114v4](https://arxiv.org/html/2510.10114v4)
- LinearRAG medical retrieval (evidence recall / context relevance), Fact / Complex / Summarize / Creative: vanilla RAG 86.24/63.71, 84.97/84.11, 84.14/89.94, 44.88/58.73; **LinearRAG 88.86/86.09, 87.03/81.58, 89.13/87.89, 89.08/72.74**; GFM-RAG 90.08/57.90, 85.03/33.06, 78.62/40.14, 83.51/22.87; E2GraphRAG 87.84/69.74, 87.08/62.67, 89.17/71.63, 60.26/35.84 — [arXiv 2510.10114v4](https://arxiv.org/html/2510.10114v4)
- RAGU (arXiv 2607.11683) reports HippoRAG2 at 72.4 on medical Fact Retrieval against RAGU's 54.2. I saw only a search-snippet excerpt, so treat it as unverified — [arXiv 2607.11683](https://arxiv.org/pdf/2607.11683)
- AtomicRAG (arXiv 2604.20844) claims to beat the strongest baseline on all four medical types **with a Qwen2.5-14B judge**, so its numbers are not comparable with the gpt-4o-mini-judged leaderboard. Its tables could not be extracted. Code: github.com/7HHHHH/AtomicRAG — [arXiv 2604.20844](https://arxiv.org/pdf/2604.20844)

### Inferences
- The closed-book numbers disagree: 67.1 (G-reasoner, apparently a 4-type average) against 42.10 (LinearRAG, probably a different subset or aggregation). Either way, gpt-4o-mini already knows much of the NCCN patient-guideline content, which compresses every retrieval method's margin. **Run and report a closed-book arm.** It shows how much of each arm's score comes from retrieval.
- The two highest medical entries (FalkorDB, G-reasoner) are **not** pure graph-walk systems. FalkorDB fuses chunk, entity and relation retrieval at a much larger context (15 chunks against your 2,000 tokens) and adds text-to-Cypher. G-reasoner is a trained GNN over a 4-layer graph that includes documents. Neither is a fair "same context budget" comparison against your vector arm.
- Per-type pattern: graph methods win Complex Reasoning (APR +12, PathRAG +9, HippoRAG2 +3.4 over RAG w/ rerank) and Creative (HippoRAG2 +7.5). Fact retrieval is a tie (HippoRAG2 +1.6). On Summarize, graph methods lose or tie except Fast-GraphRAG (+2.1). With your Complex score already at 66.5, a credible target is **Complex ≥ 70–71** (the APR/PathRAG level) while holding Fact and Summarize.

### Gaps
- graphrag-bench.github.io was not fetched directly. The leaderboard numbers are as reproduced by FalkorDB (a vendor) and by APR.
- No per-type medical numbers were found for G-reasoner, GFM-RAG, NodeRAG, HyperGraphRAG, KG2RAG or LinearRAG (LinearRAG reports a single medical GPT-Acc).
- PathRAG's 0.678 comes from APR's Table 1, not from the PathRAG authors.

## 2. Which 2025–2026 methods report beating strong dense (+reranker) baselines, and under what conditions

### Takeaway
The credible wins over strong dense retrievers come from **HippoRAG 2-family PPR with passage nodes** (+2.8 F1 average over NV-Embed-v2), **LinearRAG** (+2.0 medical GPT-Acc over dense top-5, with zero LLM indexing tokens), **EA-GraphRAG routing + RRF fusion** (+6.3 Acc over ColBERTv2 and +3.1 over HippoRAG2 on a mixed set), and **G-reasoner/GFM-RAG** (trained GNNs). None of these compares against a dense retriever *plus a cross-encoder reranker* at an equal context budget. That baseline, which is yours, is the hardest one and is essentially untested in the literature.

### Cited Findings
- LinearRAG 2Wiki efficiency: indexing 249.78 s with 0 LLM tokens, retrieval 0.093 s/query, accuracy 66.95. HippoRAG2 takes 1,147 s, 4.98M prompt + 1.22M completion tokens and 1.694 s/query for 58.85. LightRAG takes 4,933 s, 35.5M + 51.2M tokens and 10.96 s/query for 47.10. At 5M corpus tokens LinearRAG indexes in 1,410 s against RAPTOR's 18,034 s — [arXiv 2510.10114v4](https://arxiv.org/html/2510.10114v4)
- LinearRAG method: a Tri-Graph of passage, sentence and entity nodes built with spaCy NER and **no relation extraction**. Stage 1 spreads activation from query entities through sentences (up to 4 iterations, pruning threshold). Stage 2 runs PPR (damping about 0.85) over the passage–entity graph with λ = 0.05 and top-k = 5. Embeddings are all-mpnet-base-v2; generator and judge are gpt-4o-mini — [arXiv 2510.10114v4](https://arxiv.org/html/2510.10114v4)
- EA-GraphRAG (arXiv 2602.03578):
  - An MLP scores query complexity from 85 parse features. Queries above τH go to the graph, queries below τL go to dense retrieval, and the middle band gets weighted RRF (graph weight s(q), dense weight 1−s(q)).
  - The router is trained on 200 "disagreement" samples, where exactly one arm answers correctly. The graph is HippoRAG2-style (OpenIE triples, synonymy edges, LLM reranker, PPR). gpt-4o-mini, top-k 5.
  - Mix set (4,000 queries, 1,000 train / 3,000 test), Acc / GPT-Acc: ColBERTv2 65.3/70.2, HippoRAG2 68.5/73.6, **EA-GraphRAG 71.6/76.9**. 2Wiki: 56.4 → 67.7 → 76.3.
  - Ablation on Mix: +dense 65.1, +graph 70.5, +fusion 71.6.
  - Retrieval latency per query: dense 0.08 s, graph 3.23 s, router without fusion 1.14 s, full system 2.19 s.
  - No reranker on the dense baselines.

  — [arXiv 2602.03578v1](https://arxiv.org/html/2602.03578v1)
- HippoRAG 2 beats dense retrieval for every embedder tested (MuSiQue subset, Recall@5): GTE-Qwen2-7B 63.6 → 68.8, GritLM-7B 66.0 → 71.6, NV-Embed-v2 69.7 → 74.7 — [arXiv 2502.14802](https://arxiv.org/html/2502.14802)
- APR (AutoPrunedRetriever) reports +1.8 to +10.8 points over the strongest baseline on five complex-reasoning benchmarks, with up to 96% fewer input tokens — [arXiv 2602.04926](https://arxiv.org/abs/2602.04926)
- RouteRAG (arXiv 2512.09487) uses an RL-trained policy to choose graph or text retrieval during multi-turn reasoning and claims significant gains on five QA benchmarks. I saw the abstract-level claim only — [arXiv 2512.09487](https://arxiv.org/html/2512.09487v1)

### Inferences
- The most transferable recipe for a 48h build is **"dense retriever (identical to the vector arm) + PPR over the entity/passage graph, fused with RRF, then the same cross-encoder reranker, at the same token budget."** EA-GraphRAG's ablation shows fusion beats either list alone (+1.1 over graph only and +6.5 over dense only on Mix). This is fair as long as the vector arm keeps the same reranker and budget. The claim becomes "adding the graph to the identical dense pipeline adds X points".
- LinearRAG is the cheapest option and the one most likely to fit the cost story: zero LLM indexing tokens and about 0.1 s/query. But it uses spaCy NER, which is weak on lowercase medical terms (see selfgraph notes). Replace the NER with SelfGraph's LLM entity pass, or with a medical NER such as scispaCy (not verified for this corpus).

### Gaps
- I found no 2025–2026 paper comparing a graph method against dense + cross-encoder reranker at equal context on GraphRAG-Bench medical.
- I did not fetch NodeRAG, HyperGraphRAG, KG2RAG, PathRAG or E2GraphRAG primary papers in this session. Only the secondary numbers above (E2GraphRAG via LinearRAG, PathRAG via APR) are available.

## 3. Which tricks matter most, and which are fair if withheld from the vector arm

### Takeaway
From the HippoRAG 2 ablations, the big levers are **query-to-triple linking** (switching to NER-to-node or query-to-node linking drops average Recall@5 by 12.5–27.5 points) and **passage nodes in PPR** (+6.1 average R@5). LLM recognition-memory filtering is worth only about 0.7. On your corpus the largest available levers are probably not graph-internal. They are fusion with the dense list, the shared reranker, and per-type answer prompting. Anything that is not graph-specific (reranker, query decomposition, answer prompt, context budget) must be given to both arms, or the win will not survive scrutiny.

### Cited Findings
- HippoRAG 2 Table 4, Recall@5 on MuSiQue / 2Wiki / HotpotQA / average:
  - full: 74.7 / 90.4 / 96.3 / 87.1
  - NER-to-node linking: 53.8 / 91.2 / 78.8 / 74.6
  - query-to-node linking: 44.9 / 65.5 / 68.3 / 59.6
  - **without passage node: 63.7 / 90.3 / 88.9 / 81.0**
  - without filter: 73.0 / 90.7 / 95.4 / 86.4

  The paper has no separate synonym-edge ablation — [arXiv 2502.14802](https://arxiv.org/html/2502.14802)
- HippoRAG 2 hyperparameters: passage-node weight factor 0.05 (Table 5 MuSiQue validation R@5 at 0.01/0.05/0.1/0.3/0.5: 79.9/80.5/79.8/78.4/77.9); top-5 triples sent to the filter; synonym threshold 0.8; PPR damping 0.5; filter LLM Llama-3.3-70B with a DSPy-tuned prompt — [arXiv 2502.14802](https://arxiv.org/html/2502.14802)
- On medical, the HippoRAG2 implementation has **lower evidence recall** than vanilla RAG (73.6 vs BM25 87.9 in G-reasoner's table, and 78.7 vs 86.2 on Fact in GraphRAG-Bench Table 6) but higher context relevance (87.96 vs 63.71). It retrieves fewer, more relevant passages — [arXiv 2509.24276v3](https://arxiv.org/html/2509.24276v3); [arXiv 2506.05690](https://arxiv.org/html/2506.05690)
- In its own medical retrieval table, LinearRAG's gains are mostly in **context relevance** (Fact 86.09 vs 63.71; Creative recall 89.08 vs 44.88), not in recall on Fact or Complex — [arXiv 2510.10114v4](https://arxiv.org/html/2510.10114v4)
- GraphRAG-Bench maintainers' position (issue #55): the benchmark is "end-to-end... as each framework is designed to be used". Framework-specific answer prompts, context pruning and query decomposition are treated as part of the system. The issue author argues the answer prompt must be identical across systems — [GraphRAG-Bench issue #55](https://github.com/GraphRAG-Bench/GraphRAG-Benchmark/issues/55)
- FalkorDB's top score uses text-to-Cypher (22% of medical answers) and a hand-authored ontology. Both are graph-native capabilities a vector index cannot replicate — [FalkorDB accuracy page](https://docs.falkordb.com/graphrag/graphrag-accuracy-benchmark)

### Inferences (prioritised; fairness noted)
1. **Passage nodes + query-to-triple seeding in PPR** (graph-native, fair). Check that your PPR arm includes passage nodes with weight about 0.05 and seeds from query–triple embedding similarity, not keyword or NER matches. SelfGraph's built-in seeding is BM25/synonym or entity-embedding (selfgraph notes §4), which is closer to the weak "query-to-node" variant (−27.5 R@5 in the ablation). This is likely why you are only at parity. **Highest-ROI fix.**
2. **RRF fusion of the dense list and the PPR list, then the shared reranker, at the same 2,000-token budget** (fair only if the vector arm has the same reranker). Expected gain per EA-GraphRAG: several points on multi-hop.
3. **Routing by question type or complexity** (fair as a graph-arm feature if the router is trained on a dev split, not the test set). For example, Fact goes to dense, Complex goes to fusion, and Summarize/Creative go to graph context with relation lines. GraphRAG-Bench's question_type label is a gold field, so routing on it is leakage. Use a classifier on the question text.
4. **Graph relation lines in context** (`GRAPH | A -[R]-> B`) for Complex and Creative (graph-native, fair). HippoRAG2 and LightRAG beat vanilla RAG on Creative by 7+ points, and on Creative your vector arm is weakest.
5. **Recognition-memory LLM filter**: only about +0.7 R@5 and it costs an LLM call per query. Skip it unless there is time to spare.
6. **Synonym edges** (embedding cosine ≥ 0.8 between entity names): cheap and graph-native. Useful for medical abbreviations (NSCLC ↔ non-small cell lung cancer). The impact is not separately ablated in the literature.
7. **Community summaries for Summarize**: MS-GraphRAG global scores 28.56 average and 19.27 on unanswerable questions in other studies. Not worth it for this corpus, where Summarize is already 88.5 for vector.
8. **Do NOT give only the graph arm**: a bigger context budget, query decomposition, a different answer prompt, a higher temperature, or a stronger embedder. Each one alone can explain a 3–10 point gap.

### Gaps
- Synonym-edge contribution is not ablated in any source found.
- There is no published evidence that cross-encoder reranking after PPR helps or hurts.

## 4. Is GraphRAG-Bench medical the best benchmark? Alternatives

### Takeaway
GraphRAG-Bench medical is still the best fit for the theme (own corpus, gold answers, gold evidence, a public leaderboard of graph methods), but it has two weaknesses. There is **no official test split** (a single HF "train" split), and **gpt-4o-mini closed-book already scores about 67** on it. If organisers enforce "official test split" strictly, or you want a cleaner graph edge, **2WikiMultiHopQA / MuSiQue in the HippoRAG 2 setting** are the benchmarks where graph-vs-dense margins are largest and best documented. They are not medical, however.

### Cited Findings
- Graph margins over strong dense retrieval are largest on 2Wiki: HippoRAG 2 F1 71.0 vs NV-Embed-v2 61.5, R@5 90.4 vs 76.5. On MuSiQue: 48.6 vs 45.7 — [arXiv 2502.14802](https://arxiv.org/html/2502.14802)
- On 2Wiki, LinearRAG GPT-Acc is 63.7 vs dense top-5 43.0. On medical the gap is only 63.72 vs 61.68 — [arXiv 2510.10114v4](https://arxiv.org/html/2510.10114v4)
- On 2Wiki, EA-GraphRAG GPT-Acc is 81.5 vs ColBERTv2 62.7 — [arXiv 2602.03578v1](https://arxiv.org/html/2602.03578v1)
- GraphRAG-Bench data problems: a duplicate Novel question ID with conflicting gold answers (`Novel-55f0c0e2`) — [FalkorDB accuracy page](https://docs.falkordb.com/graphrag/graphrag-accuracy-benchmark). An open issue questions gold answers (#62, "对于标准答案的疑惑", meaning "doubts about the reference answers") and question-type distribution (#52) — [GraphRAG-Bench issues](https://github.com/GraphRAG-Bench/GraphRAG-Benchmark/issues)
- G-reasoner's medical table: ColBERTv2 (71.8) beats HippoRAG 2 (64.9) and LightRAG (63.9) — [arXiv 2509.24276v3](https://arxiv.org/html/2509.24276v3)

### Inferences
- **Recommendation:** stay on GraphRAG-Bench medical (switching benchmarks mid-hackathon is high-risk), and make **Complex Reasoning (509 questions) the headline**. Report all four types honestly. If time allows, add a 2Wiki or MuSiQue run (the HippoRAG 2 release corpora have dev sets used as test in the literature) as a "generalises to standard multi-hop" slide, where the expected graph margin is 5–10 points.
- MedHopQA (hidden answers), MIRAGE (MCQ, huge corpus) and BioHopR (no text corpus) remain poor fits (see the earlier notes).
- MultiHop-RAG is a news corpus with an official query set. Graph wins there are on Comparison and Temporal questions (earlier notes), but loses on Null.

### Gaps
- I did not verify whether the hackathon organisers accept "full released set as test" for GraphRAG-Bench.

## 5. Cost and latency engineering

### Takeaway
The cheapest credible graph is **LinearRAG-style** (no LLM relation extraction, about 0.1 s/query). The middle option is **HippoRAG 2-style OpenIE** (about 5–12M tokens per 10k passages, about 1.2–1.7 s/query). LightRAG and MS-GraphRAG are 10–40x more expensive at indexing and about 10 s/query. Report indexing cost amortised per question, plus p50/p95 query latency for both arms.

### Cited Findings
- LinearRAG Table 2 (2Wiki), indexing s / retrieval s per query / prompt M / completion M: LinearRAG 249.78 / 0.093 / 0 / 0; HippoRAG2 1,147.01 / 1.694 / 4.98 / 1.22; GFM-RAG 1,202.77 / 1.211 / 3.05 / 0.98; RAPTOR 1,323.57 / 0.062 / 0.81 / 0.03; E2GraphRAG 534.60 / 0.053 / 0.78 / 0.08; LightRAG 4,933.22 / 10.963 / 35.52 / 51.16; G-retriever 2,745.94 / 11.487 / 6.05 / 2.26 — [arXiv 2510.10114v4](https://arxiv.org/html/2510.10114v4)
- EA-GraphRAG: dense retrieval 0.08 s, graph 3.23 s, routed 1.14 s, routed + fusion 2.19 s per query — [arXiv 2602.03578v1](https://arxiv.org/html/2602.03578v1)
- G-reasoner: 0.2 s per sample on G-bench CS. Medical latency not reported — [arXiv 2509.24276v3](https://arxiv.org/html/2509.24276v3)
- Medical average prompt tokens per query: RAG 954, HippoRAG2 1,020, APR 1,222, Fast-GraphRAG 4,298, PathRAG about 28k (Complex), LightRAG about 100k — [arXiv 2602.04926v2](https://arxiv.org/html/2602.04926v2)

### Inferences
- **Indexing:** the medical corpus is about 230k tokens, which is about 510 chunks at 512/64. With only the SelfGraph entity and relation passes (disable preferences and decisions), that is about 1,000 extraction calls. Cache them on disk keyed by (chunk hash, prompt version, model), so `make eval` never re-extracts. Ship the cached graph snapshot (`export_snapshot`) in the repo, or as a release artifact, plus a `make index` target for anyone who wants to rebuild.
- **Query latency:** precompute PPR inputs. Load the entity–passage adjacency from HydraDB once into a scipy sparse matrix and run PPR in-process (a 10–20 iteration power method on a graph of a few thousand nodes takes milliseconds). HydraDB OSS exposes only `algo.SPpaths/SSpaths/MSpaths/degree`, with no PPR (earlier notes). Doing PPR through Cypher round-trips would be slow and would hit the 250,000-candidate scan admission limit ([hydradb #440](https://github.com/hydra-db/hydradb/issues/440)).
- **Batching:** embed all triples and entities once, then batch query embeddings. Run the reranker on the GPU, or use a small cross-encoder (bge-reranker-base) for both arms.
- **Extraction model:** gpt-4o-mini (the same as the generator) avoids the "a stronger model built the graph" objection. If you use a different model for extraction, disclose it. It is not a rule violation (the rule covers the answer LLM), but judges may ask.

### Gaps
- No published medical-corpus indexing cost for any method. The estimate above is arithmetic only.
- I did not measure SelfGraph or HydraDB ingest throughput.

## 6. HydraDB 0.5 / SelfGraph: what is new since the 13 Dec notes, and what bites retrieval quality

### Takeaway
HydraDB is still on 0.5.0 (released 20 Nov 2026; no newer release as of 14 Dec). Its open issues are mostly Cypher correctness and write-path bugs, and none blocks read-only retrieval if you avoid aggregates and float comparisons. SelfGraph's built-in `retrieve` has structural limits that explain parity with vector: at most **6 passages**, BM25-only passage scoring, and a stemming bug. For a benchmark win, use SelfGraph for **extraction and storage in HydraDB**, and implement HippoRAG-2-style seeding + PPR + RRF in your own code over the graph you read back.

### Cited Findings
- HydraDB releases: v0.5.0 (2026-11-20), v0.4.0 (2026-11-14), v0.3.0 (2026-10-25), v0.2.0 (2026-09-30) — [hydradb releases](https://github.com/hydra-db/hydradb/releases)
- Open HydraDB issues filed or updated 10–14 Dec 2026:
  - [#446](https://github.com/hydra-db/hydradb/issues/446) `count(n)` on a bound node fails (use `count(*)`)
  - [#440](https://github.com/hydra-db/hydradb/issues/440) broad scans rejected above 250,000 candidates
  - [#442](https://github.com/hydra-db/hydradb/issues/442) graph-node exits if LOCAL_PATH does not exist
  - [#443](https://github.com/hydra-db/hydradb/issues/443) a retried edge write with a changed payload drops new properties
  - [#379](https://github.com/hydra-db/hydradb/issues/379) sum/avg reject floats
  - [#380](https://github.com/hydra-db/hydradb/issues/380) mixed types break ordered comparisons
  - [#378](https://github.com/hydra-db/hydradb/issues/378) variable-length MATCH ignores a repeated variable
  - [#437](https://github.com/hydra-db/hydradb/issues/437) unbounded adjacency fallback under indexer lag
  - [#422](https://github.com/hydra-db/hydradb/issues/422) pooled connection reuse after server idle close

  — [hydradb issues](https://github.com/hydra-db/hydradb/issues)
- SelfGraph retrieval issues:
  - [#1558](https://github.com/hydra-db/selfgraph/issues/1558) (open, 14 Dec): the stemmer never matches words ending in -us/-is/-as to their plurals, so `retrieve` misses "viruses" and similar terms. This is relevant to medical vocabulary ("metastasis/metastases", "virus/viruses").
  - [#1391](https://github.com/hydra-db/selfgraph/issues/1391) (open): `retrieve` reads source chunks twice, a performance issue.
  - [#1437](https://github.com/hydra-db/selfgraph/issues/1437) (open): renaming an entity erases its old name from search.
  - [#1407](https://github.com/hydra-db/selfgraph/issues/1407) (closed 14 Dec): a HydraDB hub-scan performance fix.
  - [#1451](https://github.com/hydra-db/selfgraph/issues/1451) (closed): embedding retrieval held 282 MiB on a 6,000-entity graph.
  - [#834](https://github.com/hydra-db/selfgraph/issues/834) (closed): embedding seeds are now stored.
  - [#245](https://github.com/hydra-db/selfgraph/issues/245) (closed): PPR tie ordering was nondeterministic across processes.
  - [#733](https://github.com/hydra-db/selfgraph/issues/733) (closed): retrieve ordered facts by write time instead of seed score.

  — [selfgraph issues](https://github.com/hydra-db/selfgraph/issues)
- The SelfGraph retrieval constants `_MAX_PASSAGES = 6` and `_PASSAGE_BUDGET_PERCENT = 60` are hard-coded, and passages are scored by BM25 — [selfgraph retrieval.py](https://github.com/hydra-db/selfgraph/blob/main/src/selfgraph/retrieval.py) (from the earlier notes)

### Inferences
- Pin a SelfGraph `main` commit at or after 14 Dec to pick up #1407, #834, #1451 and #245. Otherwise determinism (needed for `make eval` reruns) and memory become problems. Re-check #1558 before relying on SelfGraph's lexical seeding, or bypass it with embedding-based query-to-triple seeding.
- Architecture that satisfies "built on HydraDB + SelfGraph" and can still win:
  1. SelfGraph LLM extraction with a medical schema, writing to HydraDB.
  2. A one-time Cypher export of `(:Entity)-[:RELATES]->(:Entity)` and the entity–chunk mentions into memory.
  3. Your own PPR with passage nodes, query-to-triple seeding and synonym edges.
  4. RRF with the FAISS list.
  5. The shared reranker.
  6. Path and citation display via SelfGraph `find_path` / `check_citations` for the demo.

  State this plainly in the README.

### Gaps
- No published retrieval latency for HydraDB at this graph size.
- I did not confirm whether a SelfGraph `main` release (0.3.1) shipped on PyPI after 13 Dec.

## 7. Evaluation pitfalls: judge variance, parse failures, significance, leakage

### Takeaway
The official `generation_eval` **silently** corrupts scores in four ways (issue #61, filed 10 Dec 2026). Any arm whose answers are longer (Creative, Summarize) or whose judge output is malformed gets lower or missing scores without warning. Your Creative 47.1, against the published 60.6, is a red flag for exactly this. Fix the scorer (a public patch exists), score both arms on the **identical** set of question IDs, report missing counts, and use paired tests on the full type subsets.

### Cited Findings
- Issue #61 failure modes at commit `fdbab59`:
  - **F1:** answer-correctness parsing uses strict `json.loads`. A code-fenced judge reply leads to factuality = 0, so the score becomes 0.25 × similarity. With gemma3:12b every answer scored 0.19–0.25.
  - **F2:** a pydantic `ValidationError` is not caught, so the sample is **dropped from all metrics**. With gpt-4o-mini this happened to 2–5 of 100 answers per system, so systems are averaged over different subsets.
  - **F3:** faithfulness verdicts without a `reason` field are discarded, giving NaN. This hit 21–24 of 25 Creative answers.
  - **F4:** a 30 s API timeout with 3 retries gives NaN on long answers. Raising it to 180 s fixed this.

  — [GraphRAG-Bench issue #61](https://github.com/GraphRAG-Bench/GraphRAG-Benchmark/issues/61)
- A patch exists: [graphrag-bench-strict-scorer](https://github.com/bhanuswami026/graphrag-bench-strict-scorer) (DOI 10.5281/zenodo.25048786). It records failures as missing, reports missing counts and saves raw judge responses. It is third-party and not merged upstream — [issue #61 comment](https://github.com/GraphRAG-Bench/GraphRAG-Benchmark/issues/61)
- Even the top leaderboard entry was scored on 2,053 of 2,062 medical answers because of skipped judge failures — [FalkorDB accuracy page](https://docs.falkordb.com/graphrag/graphrag-accuracy-benchmark)
- The paper's α weight was a typo. The code uses 0.75 factual F1 + 0.25 semantic similarity, as the maintainer confirmed — [GraphRAG-Bench issue #37](https://github.com/GraphRAG-Bench/GraphRAG-Benchmark/issues/37)
- A user could not reproduce HippoRAG2's medical metrics: recall was higher and relevance lower than the paper reported — [GraphRAG-Bench issue #57](https://github.com/GraphRAG-Bench/GraphRAG-Benchmark/issues/57)
- Published framework runs used different answer prompts per framework — [GraphRAG-Bench issue #55](https://github.com/GraphRAG-Bench/GraphRAG-Benchmark/issues/55)
- FalkorDB notes that the LLM judge "may favour certain answer styles", and that repeat runs differ — [FalkorDB accuracy page](https://docs.falkordb.com/graphrag/graphrag-accuracy-benchmark)

### Inferences
- **Before any tuning:**
  1. Apply the strict-scorer patch, or patch F1–F4 yourself.
  2. Raise the judge timeout to 180 s.
  3. Log missing counts per arm.
  4. Rescore the existing vector run.

  If Creative moves from 47 towards 60, the "graph wins Creative" story evaporates for both arms. Better to know now than on stage.
- **Answer length games:** answer correctness is statement-level F1, so verbose answers are penalised on precision and terse ones on recall. Keep one answer prompt for both arms, with per-type length guidance keyed on a *predicted* type, not the gold `question_type`.
- **Judge variance:** run the judge at temperature 0 and cache responses by (question id, answer hash). To estimate judge noise, re-judge one arm's answers 3 times and report the SD of the mean. If the noise approaches the graph–vector gap, the claim is not defensible.
- **Significance:** use paired bootstrap over question IDs (10k resamples) on per-question answer-correctness, per type. Earlier notes estimate a 95% CI of about ±4.4 points on Complex (n = 509) and about ±10 on a 100-question sample. A 100-question sample cannot show a 3–5 point win, so run the full 2,062, which at gpt-4o-mini prices is cheap. Also report a Wilcoxon signed-rank p-value. With 4 types, apply Holm correction or pre-register Complex as the primary endpoint.
- **Leakage:** there is no official dev split. Carve a fixed-seed dev split (for example 15% stratified by type, about 310 questions), tune PPR damping, fusion weights, router thresholds and prompts only on it, and report headline numbers on the remaining 85% plus the full set. Never route on the gold `question_type` field. Freeze configs in git before the final run, and have `make eval` read the frozen config.
- **Retrieval-only evidence** that does not depend on the judge: report evidence recall with the official `retrieval_eval`, plus a deterministic fuzzy-match "gold evidence sentence present in context" score and gold `evidence_relations` coverage by graph edges. These are LLM-free and resist judge-noise objections.

### Gaps
- No published estimate of run-to-run judge variance on GraphRAG-Bench answer correctness.
- I did not verify the strict-scorer patch code myself. It is third-party.
