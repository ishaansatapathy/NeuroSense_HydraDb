# Results

GraphRAG-Bench medical (commit fdbab59), **test split** (fixed 85% by hash of question id; all tuning on the other 15%). Answer model and judge: gpt-4o-mini. Context budget: 2000 tokens for every arm (a cap: whole 512-token chunks fill it less fully than sentences, see the prompt-token column). Same corpus text, prompt and temperature for every arm. `vector` = standard chunk RAG; `vector_sent` = the same sentences as the graph arm ranked by dense similarity alone (the control); `fusion_rrf` = the graph arm.

## Answer accuracy (answer_correctness x100, strict scorer)

| Arm | Fact Retrieval | Complex Reasoning | Contextual Summarize | Creative Generation | All | judged / failed |
|---|---|---|---|---|---|---|
| vector | 62.63 | 60.70 | 67.43 | 38.91 | 60.82 | 1752 / 0 |
| vector_sent | 67.80 | 66.83 | 74.38 | 50.64 | 67.03 | 1752 / 0 |
| fusion_rrf | 68.40 | 66.30 | 72.05 | 53.02 | 67.09 | 1752 / 0 |

## Difference from `vector`, paired bootstrap 95% interval (points)

| Arm | Question type | n | Difference | 95% interval | wins / losses |
|---|---|---|---|---|---|
| vector_sent | Fact Retrieval | 917 | +5.16 | [+3.23, +7.05] | 461 / 396 |
| vector_sent | Complex Reasoning | 441 | +6.14 | [+3.50, +8.85] | 251 / 184 |
| vector_sent | Contextual Summarize | 246 | +6.94 | [+3.69, +10.40] | 144 / 100 |
| vector_sent | Creative Generation | 148 | +11.73 | [+7.04, +16.34] | 90 / 55 |
| vector_sent | All | 1752 | +6.21 | [+4.87, +7.58] | 946 / 735 |
| fusion_rrf | Fact Retrieval | 917 | +5.76 | [+3.96, +7.60] | 478 / 384 |
| fusion_rrf | Complex Reasoning | 441 | +5.61 | [+3.09, +8.20] | 250 / 183 |
| fusion_rrf | Contextual Summarize | 246 | +4.62 | [+1.54, +7.81] | 137 / 108 |
| fusion_rrf | Creative Generation | 148 | +14.11 | [+9.21, +18.79] | 95 / 52 |
| fusion_rrf | All | 1752 | +6.27 | [+5.00, +7.60] | 960 / 727 |

## Difference from `vector_sent`, paired bootstrap 95% interval (points)

| Arm | Question type | n | Difference | 95% interval | wins / losses |
|---|---|---|---|---|---|
| fusion_rrf | Fact Retrieval | 917 | +0.60 | [-0.56, +1.76] | 354 / 325 |
| fusion_rrf | Complex Reasoning | 441 | -0.53 | [-2.18, +1.10] | 190 / 208 |
| fusion_rrf | Contextual Summarize | 246 | -2.32 | [-4.06, -0.64] | 107 / 125 |
| fusion_rrf | Creative Generation | 148 | +2.38 | [-0.56, +5.43] | 69 / 63 |
| fusion_rrf | All | 1752 | +0.06 | [-0.75, +0.88] | 720 / 721 |

## Evidence recall (retrieval only, no LLM): gold evidence sentences found in the context, %

| Arm | Fact Retrieval | Complex Reasoning | Contextual Summarize | Creative Generation | p50 / p95 retrieval |
|---|---|---|---|---|---|
| vector | 67.1 | 48.1 | 53.7 | 12.7 | 18.8 / 28.0 ms |
| vector_sent | 84.8 | 62.5 | 64.7 | 17.7 | 19.9 / 29.2 ms |
| fusion_rrf | 84.4 | 63.4 | 63.7 | 18.3 | 48.9 / 66.2 ms |

## Cost and latency per question (retrieval + answer)

| Arm | Questions | Prompt tokens | USD per question | p50 | p95 |
|---|---|---|---|---|---|
| vector | 1752 | 1607.7 | 0.00028 | 1.947 s | 5.505 s |
| vector_sent | 1752 | 1873.7 | 0.00033 | 1.933 s | 4.514 s |
| fusion_rrf | 1752 | 1877.1 | 0.00033 | 2.066 s | 4.72 s |

Graph build (one-off, SelfGraph + gpt-4o-mini into HydraDB): 495 chunks in 828.5 s, 14294 entity and 8231 relation extractions.
