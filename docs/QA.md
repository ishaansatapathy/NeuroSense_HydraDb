# Judge Q&A

Short, true answers to the questions judges are most likely to ask. Every number links back to a file in `runs/`.

## Benchmark

**Why a cancer benchmark for a stroke product?**
The hackathon asks for a public benchmark with gold answers. In the medical track that is GraphRAG-Bench medical,
whose documents are NCCN cancer guidelines for patients. It tests the retrieval engine, not stroke knowledge. The same
engine code then runs on stroke data in the app. We never claim a stroke accuracy from it. To check that the result
carries over, we also ran a self-made stroke check on the app's own data, and we label it as self-made.

**And on stroke data?**
A tie. On a held-out set (97 questions from templates written and committed before the run, run once) the graph
scores 83.1 vs 81.8 for vector RAG, +1.3 with a CI that crosses 0. Our first, smaller set showed a multi-hop lead of
+6.5, but only after a fix we made on seeing its first run (−2.5: cutting short cards into sentences broke them), and
that lead did not replicate. So: the graph engine is as accurate as vector RAG on stroke data; the app relies on the
graph for what similarity search cannot give, namely the safety blocks, the evidence paths and the answer check.

**Is the comparison fair?**
Both arms get the same documents, questions, answer model (gpt-4o-mini, temperature 0), prompt, 2,000-token context
budget and judge. The split (15% dev, 85% test) was declared by a hash of the question id before the test run, and
every setting was chosen on dev. The only difference is how the context is retrieved.

**How big is the win?**
On all 1,752 test questions: graph 67.1 vs standard vector RAG 60.8, +6.3 (95% CI [+5.0, +7.6]), ahead on every
question type. With the answer settings we ship (prompt v2 + one retry on refusals, for both arms), on a stratified
600-question test sample: 69.0 vs 65.4, +3.6 (CI [+1.8, +5.6]), and the graph costs less because vector RAG refuses
more often and pays for more retries.

**Doesn't a dense index over sentences do the same?**
Mostly, yes, and we say so. Our control ranks the same sentences by dense similarity alone, and it ties the graph
overall (+0.06, CI [−0.75, +0.88] on 1,752 questions; −1.2, CI [−2.7, +0.1] with the shipped settings on 600). Most of the gain comes from reading sentences from across the corpus instead of
four 512-token chunks. What the graph adds is the reason each sentence was picked (the entity and relation path,
`python -m ng.viz`), and in the app, paths that safety rules and the plan follow.

**Why not compare with Microsoft GraphRAG or LightRAG?**
We did not rerun them. Their published numbers come from the benchmark's pinned scorer, which silently drops or zeroes
8–13% of samples (GraphRAG-Bench issue #61), so they are not comparable with ours. Our scorer is the same metric with
those failures fixed; every sample is scored.

**Can I reproduce it?**
`make eval` reruns every number from the pinned data. The HydraDB graph has to be built once with `make graph` (LLM
extraction, ~14 min). We do not ship the graph snapshot because it quotes the NCCN text, which we do not redistribute.
LLM answers and judgements are cached in `runs/cache`, so a rerun on the same machine is fast and costs nothing.

**What limits accuracy now?**
With the gold evidence as context (~130 tokens) the same model and judge reach 92.1. So the limit is how precise the
retrieved context is, not the model. A bigger context did not help the graph (4,000 tokens: 68.1 vs 69.0 at 2,000), and
a stronger answer model (Gemini 4 Neon, 81-question pilot) added about 3 points to both arms and kept the lead (+6.1).

## Product

**Who is it for?**
Stroke survivors at home with one-sided weakness (partial paralysis) of the hand, arm, shoulder or lower face, whose
plan a physiotherapist reviews. Also basic language practice for aphasia, alongside a speech therapist.

**Who is it not for?**
Acute stroke (the BE-FAST check ends the session with an emergency screen), walking and balance (not in the knowledge
base), peripheral facial palsy such as Bell's palsy (face exercises pause and the plan asks for a doctor), paralysis
that is not from a stroke. With no measurable movement on the affected side, camera exercises wait for the therapist
and only mirror practice is shown.

**Is it clinically validated or approved?**
No. Plans are drafts for a physiotherapist. The camera measures a left/right ratio; no study has validated these
ratios against clinical scales, and our thresholds (0.8 / 0.9 / 0.1) are ours and need clinical review.

**How do you stop wrong medical advice?**
- Emergency and medicine questions get fixed text before any retrieval or LLM call.
- Safety blocks come from deterministic rules on the reports and knowledge-base paths, not from the LLM.
- Answers must cite `[n]` items that exist in the context; unknown citations are flagged.
- The answer may not recommend anything the context does not state.

**What about patient data?**
Phone numbers and ID-like strings are masked before anything is stored. Reports are de-identified; dates are stored
as day offsets. Each patient is one HydraDB namespace, and erasing a patient drops it (`drop_namespace`), which is how we
support erasure requests under India's DPDP Act. The Ask engine keeps the patient's graph in memory only. Photo transcription needs an explicit
consent tick.

**How fast and how expensive?**
Benchmark retrieval p50: 49 ms (graph) vs 19 ms (vector) on an RTX 4050 laptop. In the app, retrieval for one patient
takes 120–160 ms on a laptop CPU after a one-time build of about 40 s. Answers cost about $0.0004 each with gpt-4o-mini ($0.25 for 600 benchmark answers, retries included).
