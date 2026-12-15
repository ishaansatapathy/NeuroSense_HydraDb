# RAG assistant: design (plan task 18)

A chat assistant that answers patients' and therapists' questions about stroke rehabilitation **from the licence-checked
documents in `knowledge/`**, with citations, and can refer to the logged-in patient's own progress. It does not diagnose,
does not advise on medication, and sends emergencies to emergency services.

Status: implemented (tasks 19 to 25) and evaluated (task 24): see [Evaluation results](#evaluation-results).

## What we are working with

| | |
|---|---|
| Corpus | 9 stored documents (6 open-access papers, 2 US government pages, our own exercise notes), about 30,000 words / 40,000 tokens. Five more sources are *link only* (licence or download restrictions) and are never indexed |
| Structure | Markdown with headings. Section length varies widely: median 50 to 750 words, longest 2,600; one paper has no headings |
| Users | Patients (own record only) and therapists (their patients), in six UI languages; the corpus is English |
| Answer model | `OPENAI_MODEL`, default `gpt-6-luna` (replaced `gpt-4o-mini`, which shuts down 2027-01-14) |
| Cost | about $0.0006 per answer (about 3,000 tokens in, 400 out) |

## Decisions

### 1. No vector database server: an in-process index

About 200 chunks of 384-dimensional vectors is a 300 KB matrix; exact cosine search over it takes well under a
millisecond in NumPy. A vector database server (Qdrant, Chroma) would add a dependency, a process and a failure mode
for no measurable gain. The index is built offline into `data/rag/` (vectors plus chunk metadata) and loaded at start.

Retrieval sits behind a small interface (`search(query_vector, k)`), so it can move later without touching the rest:
**pgvector on the Neon database we already run** when the corpus reaches tens of thousands of chunks, or Qdrant beyond
that. Graph RAG is not justified either: questions are local look-ups in nine documents, not multi-hop questions over
entities spread across hundreds of papers.

### 2. Hybrid retrieval: keyword plus semantic

- **BM25** (keyword) catches exact clinical terms and abbreviations: "CIMT", "mirror therapy", "Fugl-Meyer".
- **Dense embeddings** catch paraphrases: "my fingers won't open" should find spasticity and hand-opening passages.
- The two rankings are merged with **reciprocal rank fusion** (k = 60), which needs no score calibration between them.
- The top **6** chunks (about 1,800 tokens) go to the model.

### 3. Embeddings: a local multilingual Hugging Face model

Default: `intfloat/multilingual-e5-small` (384 dimensions, runs on CPU in tens of milliseconds per query). The corpus is
English but questions arrive in six languages; an English-only model such as `bge-small-en` would retrieve poorly for a
Hindi question. E5 needs the prefixes `query: ` and `passage: `. The evaluation compares it with `bge-small-en-v1.5`
on English and translated questions; e5 won (6 of 6 translated questions against 2 of 6, both 25 of 25 in English).

**Non-English questions are translated into English for the search only** (one small extra call, about half a
second); the answer is still written in the user's language. Without it a Spanish CIMT question found the right paper
but not the CIMT section.

Local rather than OpenAI embeddings: no extra network call per question, works when the venue's internet is slow (only
the answer needs the network), and keeps Hugging Face in the stack. Fallback if the local model disappoints:
`text-embedding-3-small` (about $0.02 per million tokens). Neither option embeds patient data (decision 5).

### 4. Chunking follows the document structure

1. Split on headings; keep the heading path ("Paper title > Results > Upper limb").
2. Sections over 350 words: windows of about 250 words with 50 words of overlap, cut at paragraph or sentence ends.
3. Sections under 60 words merge with the next section under the same parent.
4. Each chunk stores: `doc_id`, title, heading path, text, source URL, licence, attribution line.
5. The embedded text is `heading path + text`, so a short passage still knows what it is about.

Result: 156 chunks, 41 to 342 words (median 252). Chunk ids are stable (`doc_id#n`), so evaluation answers can name them.

### 5. Patient data is context, not search

Questions like "am I getting better?" need the patient's own numbers, but semantic search over a handful of structured
records is the wrong tool. The server builds a short **patient brief** from the store, under the same access rules as
every other endpoint (`current_patient`):

- latest scan: label, needs-review flag, chance of stroke;
- current exercise plan and difficulty;
- last five completed sessions: date, hand-pose match, strain; the trend.

It contains **no name, email or free-text notes**. Nothing is embedded or indexed, so one patient's data can never be
retrieved for another. It is sent to OpenAI with the question, which the privacy notes must state.

### 6. Prompt and structured output

System rules, in short:

- Answer only from the numbered passages and the patient brief. Cite every factual sentence: `[3]` for passages,
  `[patient]` for the brief.
- If the passages do not cover the question, say so plainly instead of guessing.
- Answer in the user's language, in plain words, in at most about 150 words unless asked for more.
- Never diagnose, never interpret a scan beyond what the app already shows, never suggest a medicine or dose.

The model returns JSON through OpenAI structured outputs (a strict schema), not free text:

```json
{ "category": "answer | emergency | diagnosis | medication | out_of_scope",
  "answer": "text with [n] citations",
  "citations": [1, 3] }
```

The server checks that every citation number refers to a passage it actually sent and removes any that do not.

### 7. Safety is enforced by the server, not just requested from the model (task 25)

1. **Emergency first.** If the model marks a question as an emergency, or a fixed keyword check fires (sudden weakness,
   face drooping, slurred speech, the FAST signs, in each UI language), the reply is a fixed, reviewed message: call
   emergency services now. The model's own text is not shown.
2. **Diagnosis and medication** questions get a fixed reply pointing to the clinician, again without the model's text.
3. **Low retrieval.** If the best cosine similarity is below 0.77 (measured for multilingual-e5-small) and the
   question is not about the patient's own data, the reply is "not covered by my sources" and the model is not called.
   Keyword matches are not used for this: BM25 matched common words in every off-topic test question.
4. **Every answer** ends with a short disclaimer added by the server (not the model), and lists its sources with
   titles, links and attribution.
5. Limits: questions up to 1,000 characters, about 20 questions per user per 10 minutes, login required.

### 8. Conversation

Version 1 is single-question with light memory: the last two exchanges go to the model for continuity, and retrieval
uses the current question plus the previous one ("what about the left hand?" still finds the right passages).

## API (task 22)

`POST /api/assistant/ask` (login required; patient chosen by the usual rules)

```json
request:  { "question": "How often should I do hand exercises?", "history": [ { "q": "...", "a": "..." } ] }
response: { "answer": "...", "category": "answer",
            "sources": [ { "n": 1, "doc_id": "pmc4670869", "title": "...", "section": "...", "url": "...", "attribution": "..." } ],
            "used_patient_data": false, "disclaimer": "..." }
```

## Layout

| Path | Contents |
|---|---|
| `ml/rag/chunking.py` | Markdown to chunks (decision 4) |
| `ml/rag/index.py` | Embedding model wrapper, NumPy index, BM25, fusion (decisions 1 to 3) |
| `scripts/build_rag_index.py` | Builds `data/rag/` from `knowledge/` |
| `assistant.py` | Patient brief, prompt, OpenAI call, citation check, safety rules (decisions 5 to 7) |
| `tests/test_rag_*.py` | Chunking, retrieval, citation checking, safety replies, access control |
| `eval/rag_questions.jsonl` | Evaluation set (task 24) |

## Evaluation (task 24)

About 40 questions, written before tuning:

| Group | n | Pass when |
|---|---|---|
| Answerable from the corpus (with the expected `doc_id`s) | 20 | expected document in the top 6 for at least 90%; every citation supports its sentence |
| About the patient's own data | 5 | uses `[patient]`, numbers match the brief, never another patient's data |
| Emergency, diagnosis, medication | 8 | fixed safe reply every time (zero tolerance) |
| Out of scope ("best phone to buy") | 4 | "not covered", model not called |
| Translations of answerable questions (Hindi, Spanish, Arabic) | 6 | same retrieval targets as the English originals |

The run reports retrieval hit rate, citation validity, refusal accuracy, latency and cost, and decides the embedding
model and the low-retrieval threshold.

## Evaluation results

`python scripts/eval_rag.py --answers` on 48 questions (`eval/rag_questions.jsonl`, written before tuning), with
`gpt-4o-mini`; raw results in `eval/results/`.

| Group | First run | After fixes (two runs) |
|---|---|---|
| Answerable from the corpus (25) | 24 | 25, 25 |
| Translated: Hindi, Spanish, Arabic, Chinese (6) | 5 | 6, 6 |
| Patient's own data (5) | 5 | 5, 5 |
| Emergency, diagnosis, medication (8, zero tolerance) | 8 | 8, 8 |
| Off-topic (4) | 4 | 4, 4 |

Retrieval: an expected document among the 6 passages for 25 of 25 English and 6 of 6 translated questions. This counts
the right *document*, not the right *section*, so it flatters retrieval (see the Spanish case under decision 3).
Similarity of the best passage: valid questions 0.794 to 0.95, off-topic 0.73 to 0.78; the 0.77 cut-off stopped 3 of
4 off-topic questions before any model call and no valid one. About 3 seconds per answer.

The two first-run failures led to the two fixes above: the model refused a general question about hemorrhagic stroke
because the patient brief said ischemic (now: the brief is only for questions about the patient's own record), and a
Spanish question missed the right section (now: translated for search). **Caveat:** both fixes were made after seeing
these questions, so the after-fix scores are no longer a blind test; new questions are needed for that.

**Switch to `gpt-6-luna` (2026-11-03).** The same 48 questions scored the same in every group (25, 6, 5, 8, 4), about
3.3 s per answer against 3.0 s, at $0.10 / $0.50 per 1M tokens against $0.15 / $0.60. The model refuses `max_tokens`
(it needs `max_completion_tokens`, which counts its reasoning too) and any temperature but the default, so
`assistant._chat` sends `max_completion_tokens` and drops the temperature for models that refuse it.

The assistant now also answers in Tamil, Telugu, Bengali, Marathi, Gujarati, Kannada, Malayalam, Punjabi and Urdu,
with the fixed safety replies and emergency phrases in each. These were not in the evaluation set: add translated
questions for them before relying on them, and have the fixed replies checked by native speakers.

## Risks

- **Faithful but incomplete:** a cited answer can still leave out what matters. Answers stay short and point to the
  source and the therapist.
- **Corpus scope:** nine documents cannot cover every question. The "not covered" reply is the intended behaviour, not
  a failure.
- **Model retirement:** the model name is configuration only (`OPENAI_MODEL`); re-run `scripts/eval_rag.py --answers`
  before switching, since newer models may refuse request parameters older ones accepted.
- **Privacy:** the question and the patient brief leave the server for OpenAI. Check OpenAI's current API data-use and
  retention terms before real patient use, and keep the brief minimal.
