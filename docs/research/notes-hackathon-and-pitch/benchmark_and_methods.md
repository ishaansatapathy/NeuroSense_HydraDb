# Medical benchmark and graph-RAG methods for a graph-RAG vs vector-RAG hackathon eval (researched 13 Dec 2026)

Note on method: numbers for GraphRAG-Bench's medical subset (question counts, fields, corpus size) come from downloading the files from the Hugging Face dataset repo and counting them directly on 13 Dec 2026. Everything else is quoted from the papers and repos linked inline.

## 1. GraphRAG-Bench (Xiang et al., arXiv 2506.05690): medical subset details

### Takeaway
GraphRAG-Bench's medical subset is the best fit for this hackathon's theme. It has 2,062 questions over a single corpus of about 175k words of NCCN patient guidelines, gold answers, gold evidence sentences and gold "evidence_relations". It also has published per-method medical results for vanilla RAG with and without a reranker, HippoRAG2, LightRAG, MS-GraphRAG, Fast-GraphRAG, RAPTOR and Lazy-GraphRAG. Its biggest weakness against the hackathon rules is that **there is no official train/dev/test split**. The whole release is a single HF split called "train", and the paper evaluates on all of it. The code is MIT-licensed, but the licence for the NCCN-derived text is unclear.

### Cited Findings
**Paper / version**
- Title "When to use Graphs in RAG: A Comprehensive Analysis for Graph Retrieval-Augmented Generation". The arXiv HTML page header reads "arXiv:2506.05690v3 [cs.CL] 22 Feb 2026" — [arXiv HTML](https://arxiv.org/html/2506.05690)
- The medical domain integrates "tightly structured domain data from NCCN medical guidelines" with explicit hierarchies and dense conceptual relations. The novel domain uses pre-20th-century Gutenberg novels — [arXiv HTML](https://arxiv.org/html/2506.05690)
- GPT-4.1 was used for logic mining and question refinement during dataset construction (App. C.2, C.6). Verification used "advanced models combined with human checking", with no model named (App. C.5). GPT-4o-mini is the default generation backbone (G.2; Table 2/3 captions) — [arXiv HTML](https://arxiv.org/html/2506.05690)

**Files, format, fields (verified by download, 13 Dec 2026)**
- HF repo files: `Datasets/Corpus/medical.json` (1,055,158 bytes), `Datasets/Questions/medical_questions.json` (2,210,142 bytes), plus novel equivalents and parquet copies. The GitHub repo mirrors them under `Datasets/` — [HF tree API](https://huggingface.co/api/datasets/GraphRAG-Bench/GraphRAG-Bench/tree/main/Datasets?recursive=true); [GitHub tree](https://github.com/GraphRAG-Bench/GraphRAG-Benchmark)
- The medical corpus is a JSON list holding **one** object, `{"corpus_name": "Medical", "context": <one long string>}`. That string is 1,052,159 characters, or **174,610 whitespace words**. It starts "About basal cell skin cancer What is basal cell skin cancer?…" and contains several "NCCN Guidelines for Patients" booklets concatenated together, including basal/squamous cell skin cancer, glioma, bladder, kidney, colon, NSCLC, prostate, ALL, soft tissue sarcoma, adrenal tumors, nausea and vomiting, and distress during cancer care — [downloaded medical.json](https://huggingface.co/datasets/GraphRAG-Bench/GraphRAG-Bench/resolve/main/Datasets/Corpus/medical.json)
- There are no document boundaries or chunk IDs, so every system must do its own chunking. That makes "same chunks for both systems" easy to enforce — [same file](https://huggingface.co/datasets/GraphRAG-Bench/GraphRAG-Bench/resolve/main/Datasets/Corpus/medical.json)
- **2,062 medical questions** with fields `id, source, question, answer, question_type, evidence, evidence_relations`. `evidence` and `evidence_relations` are stored as stringified Python lists, so parse them with `ast.literal_eval`. Some `evidence_relations` values are plain strings — [downloaded medical_questions.json](https://huggingface.co/datasets/GraphRAG-Bench/GraphRAG-Bench/resolve/main/Datasets/Questions/medical_questions.json)
- Questions per type: **Fact Retrieval 1,098; Complex Reasoning 509; Contextual Summarize 289; Creative Generation 166**. Median gold-answer length is 10, 17, 29 and 119.5 words respectively — [same file](https://huggingface.co/datasets/GraphRAG-Bench/GraphRAG-Bench/resolve/main/Datasets/Questions/medical_questions.json)
- Example Complex Reasoning item: "Why is a patient with fair skin and a history of organ transplant at particularly high risk for developing basal cell carcinoma?" Its gold answer combines two independent risk-factor facts — [same file](https://huggingface.co/datasets/GraphRAG-Bench/GraphRAG-Bench/resolve/main/Datasets/Questions/medical_questions.json)
- HF dataset card: subsets "medical" (2.06k rows) and "novel" (2.01k rows), a **single split named "train"**, 4,072 rows in total. The HF viewer showed a Parquet "corrupt input" error — [HF dataset card](https://huggingface.co/datasets/GraphRAG-Bench/GraphRAG-Bench)
- Licence: the repo LICENSE is **MIT, "Copyright (c) 2025 XMU-DeepLIT"** — [LICENSE](https://raw.githubusercontent.com/GraphRAG-Bench/GraphRAG-Benchmark/main/LICENSE)

**Official evaluation scripts**
- Generation eval: `python -m Evaluation.generation_eval --mode API --model gpt-4o-mini --base_url https://api.openai.com/v1 --embedding_model BAAI/bge-large-en-v1.5 --data_file ./results/lightrag.json --output_file ./results/evaluation_results.json`. Retrieval eval uses the same arguments with `Evaluation.retrieval_eval`. Mode can be "API" or "ollama". The judge model is whatever `--model` names; the examples use gpt-4o-mini — [Evaluation/README.md](https://raw.githubusercontent.com/GraphRAG-Bench/GraphRAG-Benchmark/main/Evaluation/README.md)
- Metrics per type: Fact Retrieval and Complex Reasoning use ROUGE-L and Answer Correctness. Contextual Summarize uses Answer Correctness and Coverage. Creative Generation uses Answer Correctness, Coverage and Faithfulness. Retrieval metrics are Context Relevancy and Evidence Recall — [Evaluation/README.md](https://raw.githubusercontent.com/GraphRAG-Bench/GraphRAG-Benchmark/main/Evaluation/README.md)
- The results-file schema expected by the eval is `id, question, source, context, evidence, question_type, generated_answer, gold_answer` — [HF dataset card](https://huggingface.co/datasets/GraphRAG-Bench/GraphRAG-Bench)
- Indexing eval (`Evaluation.indexing_eval --framework {microsoft_graphrag|lightrag|fast_graphrag|hipporag2|graphml}`) reports **graph structure only** (density, connectivity, clustering). It does not measure cost — [Evaluation/README.md](https://raw.githubusercontent.com/GraphRAG-Bench/GraphRAG-Benchmark/main/Evaluation/README.md)
- How "Accuracy" is computed: it is RAGAS-style answer correctness. An LLM splits the answer and the gold answer into statements, classifies them as TP/FP/FN, and computes F1 = 2TP/(2TP+FP+FN). That is combined with embedding cosine similarity as **0.75·factual-F1 + 0.25·semantic similarity**. Code: `weights: List[float] = [0.75, 0.25]` in `Evaluation/metrics/answer_accuracy.py` — [answer_accuracy.py](https://raw.githubusercontent.com/GraphRAG-Bench/GraphRAG-Benchmark/main/Evaluation/metrics/answer_accuracy.py); [paper App. F](https://arxiv.org/html/2506.05690)
- Example runners exist for LightRAG, HippoRAG2, Fast-GraphRAG and DIGIMON (`Examples/run_*.py`) — [GitHub tree](https://github.com/GraphRAG-Bench/GraphRAG-Benchmark)

**Medical generation results (paper Table 2, GPT-4o-mini generator; ACC / ROUGE-L or Cov / FS)**

| Method | Fact ACC | Fact R-L | Reason ACC | Reason R-L | Summ ACC | Summ Cov | Creative ACC | Creative FS | Creative Cov |
|---|---|---|---|---|---|---|---|---|---|
| RAG (w/o rerank) | 63.72 | 29.21 | 57.61 | 13.98 | 63.72 | 77.34 | 58.94 | 35.88 | 57.87 |
| RAG (w/ rerank) | 64.73 | 30.75 | 58.64 | 15.57 | 65.75 | 78.54 | 60.61 | 36.74 | 58.72 |
| MS-GraphRAG | 38.63 | 26.80 | 47.04 | 21.99 | 41.87 | 22.98 | 53.11 | 32.65 | 39.42 |
| HippoRAG | 56.14 | 20.95 | 55.87 | 13.57 | 59.86 | 62.73 | 64.43 | 69.21 | 65.56 |
| HippoRAG2 | 66.28 | 36.69 | 61.98 | 36.97 | 63.08 | 46.13 | 68.05 | 58.78 | 51.54 |
| LightRAG | 63.32 | 37.19 | 61.32 | 24.98 | 63.14 | 51.16 | 67.91 | 78.76 | 51.58 |
| Fast-GraphRAG | 60.93 | 31.04 | 61.73 | 21.37 | 67.88 | 52.07 | 65.93 | 56.07 | 44.73 |
| RAPTOR | 54.07 | 17.93 | 53.20 | 11.73 | 58.73 | 78.28 | 62.38 | 59.98 | 63.63 |
| Lazy-GraphRAG | 60.25 | 31.66 | 47.82 | 22.68 | 57.28 | 55.92 | 62.22 | 30.95 | 43.79 |

Source: [arXiv HTML Table 2](https://arxiv.org/html/2506.05690). Column headers were partly garbled in extraction and reconstructed in the paper's stated order (Fact, Reasoning, Summarize, Creative).

**Medical retrieval results (paper Table 6, Evidence Recall / Context Relevance)**

| Method | Fact | Reasoning | Summarize | Creative |
|---|---|---|---|---|
| RAG (w/o rerank) | 86.24 / 63.71 | 84.97 / 84.11 | 84.14 / 89.94 | 44.88 / 58.73 |
| RAG (w rerank) | 87.83 / 64.73 | 86.49 / 85.56 | 85.87 / 91.35 | 45.23 / 60.50 |
| MS-GraphRAG (local) | 38.06 / 05.67 | 61.32 / 04.25 | 59.66 / 05.24 | 66.59 / 02.76 |
| MS-GraphRAG (global) | 65.98 / 07.46 | 78.46 / 11.72 | 89.06 / 11.72 | 85.28 / 02.73 |
| HippoRAG | 87.25 / 52.44 | 83.80 / 42.19 | 83.46 / 49.13 | 81.66 / 45.03 |
| HippoRAG2 | 78.70 / 87.96 | 77.00 / 80.94 | 77.40 / 86.85 | 61.12 / 78.64 |
| LightRAG | 80.32 / 41.27 | 82.91 / 42.79 | 85.71 / 43.11 | 81.34 / 45.17 |
| Fast-GraphRAG | 66.82 / 45.86 | 74.93 / 38.80 | 77.27 / 47.58 | 62.99 / 25.15 |
| RAPTOR | 85.40 / 69.38 | 89.70 / 53.20 | 88.86 / 58.73 | 72.70 / 52.71 |
| Lazy-GraphRAG | 74.29 / 19.90 | 78.65 / 17.50 | 78.72 / 21.35 | 83.41 / 15.09 |
| KGP | 57.51 / 27.34 | 53.51 / 26.59 | 59.38 / 56.20 | 68.42 / 43.85 |
| StructRAG | 63.25 / 37.26 | 61.75 / 35.68 | 62.55 / 32.01 | 62.76 / 46.75 |
| KET-RAG | 86.44 / 57.07 | 80.62 / 30.86 | 89.07 / 44.59 | 44.06 / 32.38 |

Source: [arXiv HTML Table 6](https://arxiv.org/html/2506.05690)

**Cost / efficiency reported**
- Average prompt tokens per query on the medical set (Figs. 8–9): V-RAG 954; HippoRAG2 1,020; RAPTOR 3,510; Fast-GraphRAG 4,298; HippoRAG 7,342; MS-GraphRAG local 39,821; LightRAG 100,310; MS-GraphRAG global 332,881 — [arXiv HTML](https://arxiv.org/html/2506.05690)
- Indexing efficiency (Table 10) is reported **only for the Novel set (one book, about 56k tokens)**, as time (s) and total tokens: MS-GraphRAG 292.45 s / 654,673; LightRAG 710.32 s / 474,172; Fast-GraphRAG 281.74 s / 251,817; HippoRAG 77.42 s / 177,961; HippoRAG2 96.71 s / 329,993; KGP 32.01 s / 89,215; RAPTOR 135.21 s / 115,541; KET-RAG 350.43 s / 517,551; Lazy-GraphRAG 253.59 s / 591,150. No dollar cost and no medical indexing numbers are given — [arXiv HTML App. G.3/Table 10](https://arxiv.org/html/2506.05690)
- Medical graph statistics per 1k tokens (Table 9): 11.8 entities, 6.2 relations, 0.48 non-isolated entity proportion, average degree 1.05, average component size 3.15 — [arXiv HTML](https://arxiv.org/html/2506.05690)
- Paper observations: "Basic RAG Matches GraphRAG in simple fact retrieval task" (Obs. 1); GraphRAG "excels in complex tasks" (Obs. 2), with better evidence recall at Levels 2–3; GraphRAG inflates prompt tokens (Obs. 8–9); HippoRAG2 builds much denser graphs (Obs. 7) — [arXiv HTML](https://arxiv.org/html/2506.05690)

### Inferences
- On the medical set, the only graph methods that beat **RAG with reranker** on Complex Reasoning ACC are HippoRAG2 (61.98 vs 58.64, +3.3), Fast-GraphRAG (61.73, +3.1) and LightRAG (61.32, +2.7). HippoRAG2 also edges it on Fact Retrieval (66.28 vs 64.73) and wins clearly on Creative ACC (68.05 vs 60.61). MS-GraphRAG loses everywhere. Vanilla RAG keeps far higher Coverage on Summarize (78.54 vs ≤52 for graph methods other than RAPTOR and HippoRAG). So the realistic headline is "graph wins on multi-hop and synthesis questions, ties or loses on lookup", not "graph wins everywhere".
- HippoRAG2 gets its gains at roughly vector-RAG query cost (1,020 vs 954 prompt tokens per query). LightRAG and MS-GraphRAG use 100–350x more tokens per query, so HippoRAG2-style personalized PageRank (PPR) over an entity/passage graph is the most defensible method under a "cost per question" rule.
- Indexing cost estimate for the medical corpus. The corpus is 174,610 words, about 230k tokens assuming about 1.3 tokens/word (not measured with a tokenizer). That is about 4x the 56k-token novel used in Table 10. Scaling linearly gives about 1.3M LLM tokens for HippoRAG2, about 1.9M for LightRAG and about 2.6M for MS-GraphRAG, all with GPT-4o-mini-class models. This is a linear extrapolation, not a reported number. It is cheap enough to fit easily in a 48h budget.
- The gold `evidence_relations` field is a ready-made "graph doing work" check. The team can measure what fraction of gold relations the constructed graph actually contains (triple or relation recall). A vector index cannot report that.
- Split problem: there is no official test split. The defensible framing is "the full 2,062-question released set is the benchmark's evaluation set, and every published number is on all of it". Use the whole set, or report Complex Reasoning (509) plus Fact Retrieval (1,098) in full. Tune nothing on it, or carve a fixed-seed dev sample for prompt tuning and say so. Whether this satisfies the judges' "official test split" rule must be checked with the organisers.
- The published numbers depend on the GPT-4o-mini generator and the RAGAS-style judge. Reproduce the "RAG w/ rerank" row with your own pipeline first, to check that your baseline is calibrated against Table 2, before claiming graph gains.

### Gaps
- No medical indexing time, tokens or latency in the paper's visible text, and no per-query wall-clock latency for any method. The leaderboard site (graphrag-bench.github.io) was not fetched and may have more.
- The paper does not explicitly name the judge LLM used for its published accuracy numbers. The repo examples use gpt-4o-mini.
- The licence for the NCCN-derived corpus text is unknown. NCCN Guidelines for Patients are copyrighted NCCN material, and the repo's MIT licence covers the code and data release, but redistribution rights for the text were not confirmed.
- The exact number of NCCN booklets in the corpus and a tokenizer-exact token count were not computed.
- I did not check whether the 22 Feb 2026 v3 tables differ from the numbers used in the ICLR 2026 camera-ready version.

## 2. Other public medical/biomedical QA benchmarks (documents + gold answers + official test split)

### Takeaway
None of the alternatives matches GraphRAG-Bench-Medical on the combination of "own text corpus + free-text gold answers + gold evidence + published graph-vs-vector numbers". MIRAGE/MedRAG is the strongest on "official test split". Its MedQA-US (1,273 test questions) and PubMedQA* (500 test questions) have official test splits and a public corpus. However, the answers are multiple-choice or yes/no, the corpora are huge (the 18 textbooks alone are 125.8k snippets), and there are no strong published graph-RAG wins on them. MedHopQA has a hidden test set. BioHopR is KG-derived and has no text corpus.

### Cited Findings
**MIRAGE / MedRAG (Xiong et al., arXiv 2402.13178, v2 23 Feb 2024)**
- 7,663 questions in total. MMLU-Med 1,089 (test sets of 6 tasks, 4 options). MedQA-US 1,273 (4-option **test** questions). MedMCQA 4,183 (**dev** set, because the test answers are not public). PubMedQA* 500 (expert-annotated **test** set, contexts removed, yes/no/maybe). BioASQ-Y/N 618 (Task B ground-truth test sets 2019–2023, snippets removed) — [MIRAGE repo](https://github.com/Teddy-XiongGZ/MIRAGE); [arXiv 2402.13178](https://arxiv.org/html/2402.13178)
- Evaluation settings are zero-shot, multi-choice, retrieval-augmented and **question-only retrieval** (options are withheld from the retriever) — [MIRAGE repo](https://github.com/Teddy-XiongGZ/MIRAGE)
- MedCorp (Table 3): PubMed 23.9M docs/snippets (avg 296 tokens); StatPearls 9.3k docs / 301.2k snippets (119); Textbooks 18 docs / 125.8k snippets (182); Wikipedia 6.5M / 29.9M (162). Table 7 lists MedCorp as 65.3M snippets against 54.2M in Table 3, so the paper is internally inconsistent — [arXiv 2402.13178](https://arxiv.org/html/2402.13178)
- Table 6 accuracy: GPT-4 CoT avg 73.44 vs MedRAG 79.97. MedRAG *hurts* GPT-4 on MMLU-Med (89.44 to 87.24) and MedQA-US (83.97 to 82.80), but helps PubMedQA* (39.60 to 70.60) and BioASQ-Y/N (84.30 to 92.56). GPT-3.5 + Textbooks on MedQA-US gives 65.91–67.40 depending on retriever, against a CoT baseline of 65.04 (Table 7) — [arXiv 2402.13178](https://arxiv.org/html/2402.13178)
- The retrievers compared are BM25, Contriever, SPECTER, MedCPT and RRF fusions — [arXiv 2402.13178](https://arxiv.org/html/2402.13178)
- A 2026 preprint that injects UMLS via GraphRAG reports modest gains with LLaMA-3-8B: PubMedQA 51.2 to 54.4, BioASQ 75.0 to 80.0. Those numbers are against the base model, not against vector RAG — [arXiv 2604.16422](https://arxiv.org/pdf/2604.16422) (seen via search snippet only)
- A CEUR workshop paper reports preliminary tests where Med-KAG did worse than its Qwen baseline on PubMedQA — [CEUR Vol-4313 glow-paper10](https://ceur-ws.org/Vol-4313/glow-paper10.pdf) (search snippet only; preliminary)

**MedHopQA (BioCreative IX shared task)**
- 1,000 expert-curated, disease-centred multi-hop QA pairs. The test questions are hidden inside 10,000 questions and **answers are not public**. Answers are at most 3 words, plus an optional long answer. Scored by Exact Match on CodaBench (one participant reported 0.55 EM). 48 submissions came from 13 teams. Some sources disagree on the test-set size (1,000 vs 10,000) — [Database (OUP) article](https://academic.oup.com/database/article/8761131); [NCBI MedHopQA](https://www.ncbi.nlm.nih.gov/research/bionlp/medhopqa); [CodaBench 7609](https://www.codabench.org/competitions/7609/)
- The HF `bigbio/medhop` / QAngaroo MedHop dataset is a different, older resource — [HF bigbio/medhop](https://huggingface.co/datasets/bigbio/medhop/blob/main/README.md)

**BioHopR (Kim, Abdulle, Wu; Findings of ACL 2025; arXiv 2505.22240)**
- Built from the PrimeKG knowledge graph, with 1-hop and 2-hop multi-answer questions. A later paper counts 10,127 questions (2,494 one-hop, 7,633 two-hop). Best model O3-mini reached 37.93% precision on 1-hop and 14.57% on 2-hop. Hosted on HF under knowlab-research — [arXiv 2505.22240](https://arxiv.org/html/2505.22240v2); [ACL Anthology](https://aclanthology.org/2025.findings-acl.668)

**MultiHop-RAG (general-domain news, used in RAG vs GraphRAG studies)**
- Query types are Inference, Comparison, Null and Temporal. Per-type results are in Section 3 below — [arXiv 2502.11371v4](https://arxiv.org/html/2502.11371v4)

### Inferences
- For "graph doing work a vector index couldn't", GraphRAG-Bench-Medical is clearly better than MIRAGE. MIRAGE's MCQ questions are mostly single-hop knowledge recall, and retrieval does not even help GPT-4 on MedQA-US or MMLU-Med (Table 6). A graph is unlikely to show a clean win there.
- If the organisers insist on an "official test split", the fallback is MIRAGE PubMedQA* (500 test) or BioASQ-Y/N (618 test). These are evaluated with exact-match accuracy, which is cheap and objective. However, the corpus would have to be restricted to a subset of PubMed (for example, the abstracts tied to those questions plus distractors) to make graph indexing affordable. That is a deviation from the official MedCorp setting.
- MedHopQA cannot be scored locally (hidden answers), so it fails the "rerun with one `make eval`" requirement. BioHopR has no document corpus, so "same text for both systems" is not possible without generating text from the KG.

### Gaps
- BioASQ and PubMedQA licences and access terms (BioASQ requires registration) were not verified from primary sources in this session.
- No published head-to-head of HippoRAG2/LightRAG/MS-GraphRAG vs vector RAG on MIRAGE was found.
- MedHopQA: I did not confirm whether CodaBench still accepts post-challenge submissions.
- BioMedHop and drug-interaction QA benchmarks were not researched (out of budget). No primary source found.

## 3. Where graph RAG beats or loses to vector RAG, and indexing cost

### Takeaway
Across three independent primary sources, graph RAG wins on multi-hop, comparison, temporal and synthesis questions and loses or ties on single-hop lookups and "null" (unanswerable) questions. HippoRAG2 is the only graph method that consistently matches or beats strong dense retrieval while costing about the same per query. LightRAG and MS-GraphRAG need 10–100x more indexing tokens and much more per-query compute.

### Cited Findings
**RAG vs GraphRAG systematic evaluation (Han et al., arXiv 2502.11371; v1 17 Feb 2025, v4 7 Nov 2026)**
- Setup: NQ, HotpotQA, MultiHop-RAG and NovelQA for QA, plus SQuALITY, QMSum and ODSum for summarization. Llama-3.1-8B/70B generators, graphs built with GPT-4o-mini, text-embedding-ada-002 embeddings — [arXiv 2502.11371v4](https://arxiv.org/html/2502.11371v4)
- MultiHop-RAG accuracy (Llama-3.1-8B), listed as Inference / Comparison / Null / Temporal / Overall: RAG 92.16 / 57.59 / 96.01 / 30.70 / 67.02; Community-Local 86.89 / 60.63 / 80.07 / 50.60 / 69.01; Community-Global 89.34 / 64.02 / 19.27 / 53.34 / 64.40; HippoRAG2 91.54 / 58.41 / 85.71 / 49.91 / 70.27 — [arXiv 2502.11371v4](https://arxiv.org/html/2502.11371v4)
- F1 on NQ: RAG 64.78 vs Community-Local 63.01 vs HippoRAG2 61.03. F1 on HotpotQA: HippoRAG2 63.01, Community-Local 61.66, RAG 60.04. Summary: "RAG wins single-hop and detail-oriented queries, while GraphRAG wins multi-hop and comparison/temporal queries" — [arXiv 2502.11371v4](https://arxiv.org/html/2502.11371v4)
- KG incompleteness: only about 65.8% (HotpotQA) and 65.5% (NQ) of answer entities appear in the extracted KG — [arXiv 2502.11371v4](https://arxiv.org/html/2502.11371v4)
- Hybrid: on MultiHop-RAG with the 70B model, Selection (routing) improves on the best baseline by 1.1% and Integration (both pipelines) by 6.4%, at higher cost — [arXiv 2502.11371v4](https://arxiv.org/html/2502.11371v4)
- LLM-as-judge position bias: swapping the order of the two answers can reverse preferences. GPT-4o is highly order-sensitive; GPT-5.4 reduces but does not remove the bias. Averaging both orders stabilizes the trends — [arXiv 2502.11371v4](https://arxiv.org/html/2502.11371v4)

**HippoRAG 2 (Gutiérrez et al., arXiv 2502.14802; v2 19 Jun 2025)**
- QA F1 (Table 2, Llama-3.3-70B reader), listed as NQ / PopQA / MuSiQue / 2Wiki / HotpotQA / LV-Eval / NarrativeQA / Avg: NV-Embed-v2 61.9 / 55.7 / 45.7 / 61.5 / 75.3 / 9.8 / 25.7 / 57.0; HippoRAG 2 63.3 / 56.2 / 48.6 / 71.0 / 75.5 / 12.9 / 25.9 / 59.8; GraphRAG 46.9 / 48.1 / 38.5 / 58.6 / 68.6 / 11.2 / 23.0 / 49.6; RAPTOR 50.7 / 56.2 / 28.9 / 52.1 / 69.5 / 5.0 / 21.4 / 48.8; LightRAG 16.6 / 2.4 / 1.6 / 11.6 / 2.4 / 1.0 / 3.7 / 6.6 — [arXiv 2502.14802](https://arxiv.org/html/2502.14802)
- Recall@5 (Table 3): NV-Embed-v2 average 73.4 vs HippoRAG 2 average 78.2. The biggest gain is on 2Wiki (76.5 to 90.4) — [arXiv 2502.14802](https://arxiv.org/html/2502.14802)
- The paper claims that "all previous structure-augmented methods underperform against the strongest embedding-based RAG methods" — [arXiv 2502.14802](https://arxiv.org/html/2502.14802)
- Indexing cost on the MuSiQue corpus (11,656 passages; Table 12), listed as input tokens / output tokens / indexing minutes / QA seconds per query: NV-Embed-v2 – / – / 12.1 / 0.3; HippoRAG 2 9.2M / 3.0M / 99.5 / 1.2; RAPTOR 1.7M / 0.2M / 100.5 / 0.6; LightRAG 68.5M / 18.3M / 235.0 / 13.3; GraphRAG 115.5M / 36.1M / 277.0 / 10.7 — [arXiv 2502.14802](https://arxiv.org/html/2502.14802)

**GraphRAG-Bench (medical)**: see Section 1. RAG matches GraphRAG on fact retrieval, and graph methods win on complex reasoning and creative tasks. Prompt tokens per query range from 954 (vector RAG) to 332,881 (MS-GraphRAG global) — [arXiv 2506.05690](https://arxiv.org/html/2506.05690)

### Inferences
- The consistent pattern across all three sources is that graphs help when the answer needs **joining facts that sit in different chunks** (multi-hop, comparison, temporal, and in medical, "risk factor A + risk factor B" style Complex Reasoning). They hurt on single-hop lookups, because graph context adds noise, and on unanswerable queries, because global summaries hallucinate (Community-Global Null = 19.27).
- The LightRAG numbers in HippoRAG 2's Table 2 (single digits) and in GraphRAG-Bench medical (competitive) differ sharply. That suggests implementation and configuration sensitivity, so a hackathon should not depend on an off-the-shelf LightRAG run being representative.
- Pitch-worthy "graph doing work a vector index couldn't" on this corpus:
  - (a) PPR or multi-hop expansion that retrieves a second evidence passage containing none of the query's terms. Show it with per-question evidence recall on Complex Reasoning.
  - (b) Coverage of gold `evidence_relations` by graph edges.
  - (c) A router that sends Fact Retrieval to vector search and Complex Reasoning to the graph. Selection and integration gains are documented in 2502.11371.
- Indexing cost scales roughly linearly with corpus tokens. MuSiQue (11,656 passages) cost HippoRAG 2 about 12.2M tokens in total and LightRAG about 86.8M. GraphRAG-Bench medical (about 230k tokens) is far smaller, so even LightRAG-class indexing is estimated at only a few million tokens (inference; see Section 1).

### Gaps
- No primary source reports medical-domain per-query wall-clock latency for graph vs vector RAG.
- The LightRAG paper's own win-rate evaluation (LLM-judge pairwise on UltraDomain) was not fetched. It is known to use pairwise LLM-judge win rates rather than gold answers, which 2502.11371 shows are position-biased.

## 4. Practical eval design: fair baseline, scoring, sample size, cost/latency

### Takeaway
Use the GraphRAG-Bench medical questions and corpus, with identical chunking, embedding model, generator LLM, prompt template and top-k context budget for both arms. Run vector RAG with and without a reranker, because the paper reports both and the reranker adds about 1–2 points. Score with the official `Evaluation.generation_eval` (RAGAS-style answer correctness, judge = gpt-4o-mini to match published numbers) and also report ROUGE-L. Report per-type results with paired bootstrap confidence intervals. Log tokens and latency per question for both indexing and querying.

### Cited Findings
- The paper's own baselines are "RAG (w/o rerank)" and "RAG (w/ rerank)". The reranker adds +1.0 Fact, +1.0 Reasoning, +2.0 Summarize and +1.7 Creative ACC on medical — [arXiv 2506.05690 Table 2](https://arxiv.org/html/2506.05690)
- The official eval uses embedding model `BAAI/bge-large-en-v1.5` for semantic similarity and `--model gpt-4o-mini` in the examples. It supports API or Ollama mode — [Evaluation/README.md](https://raw.githubusercontent.com/GraphRAG-Bench/GraphRAG-Benchmark/main/Evaluation/README.md)
- Answer accuracy is 0.75 × LLM-judged statement F1 + 0.25 × embedding cosine similarity — [answer_accuracy.py](https://raw.githubusercontent.com/GraphRAG-Bench/GraphRAG-Benchmark/main/Evaluation/metrics/answer_accuracy.py)
- The GraphRAG-Bench generator is GPT-4o-mini — [arXiv 2506.05690](https://arxiv.org/html/2506.05690)
- LLM-judge position bias is real for pairwise judging. Absolute, reference-based scoring (as GraphRAG-Bench does) avoids the pairwise-order problem — [arXiv 2502.11371v4](https://arxiv.org/html/2502.11371v4)
- Cost/latency precedent: HippoRAG 2 Table 12 reports indexing input/output tokens, indexing minutes and QA seconds per query. GraphRAG-Bench reports prompt tokens per query — [arXiv 2502.14802](https://arxiv.org/html/2502.14802); [arXiv 2506.05690](https://arxiv.org/html/2506.05690)

### Inferences (design recommendations; not from a source unless noted)
- **Fair baseline checklist:**
  - One chunker (for example 1,200 tokens with 100 overlap, or whatever the graph method uses internally, applied to both arms).
  - One embedding model (bge-large-en-v1.5 matches the eval).
  - Same generator and temperature, and same answer prompt.
  - The same retrieved-context token budget for both arms. LightRAG and MS-GraphRAG otherwise win by stuffing 100k+ tokens (Section 1 token figures).
  - Vector arm with an optional cross-encoder reranker, because the paper reports both.
  - Index both arms from the identical `medical.json` string.
- **Scoring:** primary score is the official answer-correctness ACC, judged by gpt-4o-mini, which keeps comparability with Table 2. Secondary scores are ROUGE-L and retrieval Evidence Recall (official `retrieval_eval`). Add a cheap, deterministic metric the team controls, for example "gold evidence sentence found in retrieved context" via fuzzy string match, so `make eval` gives an LLM-free sanity number. Fix the judge model, temperature and seed, and cache judge calls.
- **Sample size (back-of-envelope):** for a paired per-question comparison, the standard error of the difference is about sqrt(p_disc/n) for 0/1 outcomes, where p_disc is the share of questions where the two systems disagree. With p_disc ≈ 0.25:
  - n = 509 (all Complex Reasoning): 95% CI ≈ ±4.4 points.
  - n = 1,098 (Fact Retrieval): ≈ ±3.0 points.
  - n = 2,062: ≈ ±2.2 points.
  - The published medical gaps between HippoRAG2 and RAG w/ rerank (+3.3 Reasoning, +1.6 Fact) are therefore at or below what a single run can resolve. **Run the full type subsets rather than samples**, and report paired bootstrap CIs (10k resamples over question IDs) or a Wilcoxon signed-rank test on the continuous ACC scores. A 100-question sample (CI ≈ ±10 points) cannot show any of the published differences.
- **Cost/latency logging per question:**
  - Record prompt tokens, completion tokens, embedding calls, and wall-clock time for retrieval, generation and end-to-end, with the judge's time excluded.
  - Record one-time indexing tokens and time separately, and amortize them per question (indexing cost / 2,062).
  - Report p50 and p95 latency, and $ per question at current API prices.
  - Run with a fixed concurrency of 1 for the latency numbers, or report the concurrency used.
- **Judge-cost estimate:** the RAGAS-style judge makes 2–3 LLM calls per question. 2,062 questions × 2 arms (or 3 with the reranker) is roughly 12–18k judge calls, so cache judge outputs keyed by (question id, answer hash) so that reruns of `make eval` are cheap and deterministic.
- **Leakage hygiene:** with no official dev split, freeze prompts and hyperparameters before the final run, or tune on a fixed-seed 10% sample and report results on the other 90% as well.

### Gaps
- I found no primary source giving a recommended sample size or a significance-testing protocol for GraphRAG-Bench. The CI figures above are my own calculation, assuming about 25% disagreement between systems.
- I did not inspect the official eval's handling of failed or unparseable judge JSON (it appears to fall back to a score on JSONDecodeError). Check this before trusting per-question scores.
