# SelfGraph and HydraDB: engineering brief for a 48-hour build (as of 13 Dec 2026)

Method: shallow-cloned `hydra-db/selfgraph`, `hydra-db/hydradb` and `hydra-db/mintlify-docs` (main branch, 13 Dec 2026) and read the docs and source. Also used `gh` for releases and issues, the PyPI JSON API, and web search. Anything not stated in a primary source is marked as an inference.

**Version snapshot (verified 13 Dec 2026)**
- SelfGraph on PyPI: **0.3.0** (released 7 Dec 2026). Earlier releases: 0.0.1–0.0.4, 0.1.0, 0.2.0–0.2.2. Requires Python >=3.10. — [PyPI](https://pypi.org/project/selfgraph/); [Release v0.3.0](https://github.com/hydra-db/selfgraph/releases/tag/v0.3.0)
- SelfGraph `main` branch: `__version__ = "0.3.1.dev0"`. **The docs on `main` describe features that are not in the PyPI 0.3.0 release.** See section 1. — [src/selfgraph/__init__.py](https://github.com/hydra-db/selfgraph/blob/main/src/selfgraph/__init__.py)
- TypeScript SDK: `@hydradb/selfgraph`, tag ts-v0.3.0. — [Releases](https://github.com/hydra-db/selfgraph/releases)
- HydraDB (OSS graph DB): **0.5.0** (18 Nov 2026), Docker image `ghcr.io/hydra-db/hydradb:0.5.0` (`latest` points to it). Earlier releases: 0.4.0 (14 Nov), 0.3.0 (25 Oct), 0.2.0 (30 Sep). — [CHANGELOG](https://github.com/hydra-db/hydradb/blob/main/CHANGELOG.md); [README](https://github.com/hydra-db/hydradb/blob/main/README.md)
- Licences: SelfGraph is Apache-2.0; HydraDB is Elastic License 2.0. — [SelfGraph README](https://github.com/hydra-db/selfgraph/blob/main/README.md); [HydraDB LICENSE](https://github.com/hydra-db/hydradb/blob/main/LICENSE)

---

## 1. SelfGraph: what it is, install options and extras, Windows support

### Takeaway
SelfGraph is a Python and TypeScript SDK that turns text into a versioned knowledge graph stored in a pluggable graph database. Its core install depends only on `pydantic` and the `neo4j` driver. Install the `[llm]` extra for LLM extraction and `[mcp]` for the MCP server. Pin carefully: **PyPI 0.3.0 differs from `main`.** In 0.3.0 the default store is embedded Kuzu and there is no `SQLiteStore`. On `main`, the default is a local HydraDB node per project, and `SQLiteStore` is added. SelfGraph is pure Python and has no Windows blocker. HydraDB has to run in Docker on Windows.

### Cited Findings
- Tagline: "Turn unstructured text into a queryable, versioned knowledge graph. One SDK for graphs and ontologies, over any graph database, in Python and TypeScript." The README lists these claims: "No vector store. Retrieval walks the graph from keyword matches and returns the source passages. Embeddings are optional." It also offers an SDK, a CLI and an MCP server over the same graph. — [README](https://github.com/hydra-db/selfgraph/blob/main/README.md)
- Core dependencies are `pydantic>=2.11` and `neo4j>=5.14`. The extras are:
  - `llm`: `instructor>=1.0`, `litellm>=1.40,!=1.108.2`
  - `tokenizer`: tiktoken
  - `ner`: spaCy
  - `falkordb`, `falkordb-fast`
  - `kuzu`: `kuzu>=0.11.3`
  - `postgres`: asyncpg
  - `mcp`: `mcp>=2.2`
  - `otel`
  - `code`: pinned tree-sitter grammars
  - `all`: everything except `falkordb-fast` and `postgres`

  — [pyproject.toml](https://github.com/hydra-db/selfgraph/blob/main/pyproject.toml); [docs/install.md](https://github.com/hydra-db/selfgraph/blob/main/docs/install.md)
- Install commands: `pip install selfgraph`, `pip install "selfgraph[llm]"`, or `uv tool install "selfgraph[llm,mcp]"` / `pipx install "selfgraph[llm,mcp]"`. The `ner` extra installs no spaCy model, so you need `python -m spacy download en_core_web_sm`. — [docs/install.md](https://github.com/hydra-db/selfgraph/blob/main/docs/install.md)
- `selfgraph install` (or `selfgraph install claude cursor codex`) registers the MCP server with coding agents. `selfgraph llm enable provider/model --api-key-env MY_KEY` turns extraction on later. — [README](https://github.com/hydra-db/selfgraph/blob/main/README.md); [docs/install.md](https://github.com/hydra-db/selfgraph/blob/main/docs/install.md)
- **Version difference.** The v0.3.0 `backends.md` says: "Unset: embedded Kuzu at `~/.selfgraph/default.kuzu` when there is no URI (needs the `kuzu` extra…), and HydraDB when there is one." The v0.3.0 `__init__.py` exports CypherStore, Neo4jStore, FalkorDBStore, HydraDBStore and KuzuStore, with no SQLiteStore. — [v0.3.0 docs/backends.md](https://github.com/hydra-db/selfgraph/blob/v0.3.0/docs/backends.md); [v0.3.0 __init__.py](https://github.com/hydra-db/selfgraph/blob/v0.3.0/src/selfgraph/__init__.py)
- On `main`, the default store is "a local HydraDB node per project". Setting `SELFGRAPH_START_LOCAL=1` starts it through `graph-node` or Docker. Two features landed on 11 Dec 2026, after the 0.3.0 release:
  - the local HydraDB node per project — [issue #1185](https://github.com/hydra-db/selfgraph/issues/1185)
  - `selfgraph migrate` from SQLite or Kuzu — [issue #1186](https://github.com/hydra-db/selfgraph/issues/1186)

  — [README](https://github.com/hydra-db/selfgraph/blob/main/README.md)
- Kuzu is archived upstream. Its last release is 0.11.3 (10 Oct 2025). SelfGraph still supports it and runs CI on it. The docs advise using Kuzu "for tests, demos, and local work". — [docs/backends.md](https://github.com/hydra-db/selfgraph/blob/main/docs/backends.md)
- Windows: the docs mention Windows only for MCP sandboxed path handling (`GetFinalPathNameByHandleW`) and for file modes not applying on Windows. There is no statement that Windows is unsupported. — [docs/mcp.md](https://github.com/hydra-db/selfgraph/blob/main/docs/mcp.md); [docs/errors.md](https://github.com/hydra-db/selfgraph/blob/main/docs/errors.md)
- Upgrade notes for 0.3.0: Pydantic 2.11+ and Kuzu 0.11.3+ are required. HydraDB below 0.5.0 is rejected at connection. MCP `retrieve` leaves out the subgraph unless you pass `include_subgraph: true`. — [Release v0.3.0](https://github.com/hydra-db/selfgraph/releases/tag/v0.3.0)

### Inferences
- For a 48-hour build, choose one of these and pin it:
  - **(a)** `pip install "selfgraph[llm,tokenizer,kuzu]==0.3.0"`, then pass `HydraDBStore(...)` (or `KuzuStore`) explicitly. This is the stable release.
  - **(b)** `pip install "selfgraph[llm,tokenizer] @ git+https://github.com/hydra-db/selfgraph@<commit>"` to get `SQLiteStore` and the auto-started local HydraDB node.

  Do not follow `main` docs while running 0.3.0 without checking which version describes the feature.
- SelfGraph is pure Python with standard dependencies, so it should install cleanly on Windows with Python 3.12. The extras with native wheels (kuzu, spaCy, tiktoken) publish Windows wheels in general, but **I did not run the install on Windows.**

### Gaps
- No explicit Windows CI or support statement was found for SelfGraph.
- There is no 0.3.1 release date. I don't know when SQLiteStore and the local node will reach PyPI.

---

## 2. SelfGraph Python API and stores

### Takeaway
The entry point is `SelfGraph` (async) or `SyncSelfGraph`, built with a store. Resource namespaces are `insert`, `entities`, `relations`, `preferences` and `decisions`. The main operations are `retrieve`, `search`, `neighbors`, `find_path`, `diff`, `check_answerable`, `check_citations`, `run_cypher` and the export functions. All logic lives in the SDK, and a store implements only graph primitives, so the same code runs on HydraDB, Neo4j, Memgraph, FalkorDB, Kuzu or SQLite.

### Cited Findings
- Constructors:
  - `Neo4jStore("bolt://localhost:7687", auth=("neo4j","password"))`
  - `CypherStore(...)` for Memgraph and other Bolt/openCypher engines
  - `FalkorDBStore(host=..., port=6379)`
  - `KuzuStore("graph.kuzu")` (embedded)
  - `SQLiteStore("graph.sqlite")` (embedded; main branch only)
  - `HydraDBStore("bolt://127.0.0.1:7687", auth=("neo4j","<token>"))`, which needs HydraDB 0.5.0+
  - `PgHydraDBStore`, read-only over Postgres tables through pg_hydradb

  — [docs/backends.md](https://github.com/hydra-db/selfgraph/blob/main/docs/backends.md)
- `SelfGraph.connect(store="hydradb", uri="bolt://127.0.0.1:7687", auth="neo4j:<token>")` and `SelfGraph.from_env()` read `SELFGRAPH_STORE`, `SELFGRAPH_URI`, `SELFGRAPH_AUTH`, `SELFGRAPH_NAMESPACE` and related variables. `namespace=` keeps several graphs in one store. — [docs/backends.md](https://github.com/hydra-db/selfgraph/blob/main/docs/backends.md); [docs/quickstart.md](https://github.com/hydra-db/selfgraph/blob/main/docs/quickstart.md)
- Minimal LLM example from the README: `SelfGraph(store=..., llm=LLMConfig(provider="anthropic", model="claude-sonnet-5-5"))`, then `await graph.insert.text(...)` and `result = await graph.retrieve(...)`, and `print(result.context)`. — [README](https://github.com/hydra-db/selfgraph/blob/main/README.md)
- Entity ids are derived from type and name, for example `person:jane-doe`. — [README](https://github.com/hydra-db/selfgraph/blob/main/README.md)
- Concurrency behaviour depends on the store:
  - HydraDB, Kuzu and FalkorDB are auto-commit, so a failed batch can leave partial writes. Inserts are idempotent upserts, so you re-run.
  - HydraDB runs **one write at a time across the whole database** through a lease on a `_SgWriteLock` node.
  - Neo4j and Memgraph are transactional.

  — [docs/backends.md#concurrency](https://github.com/hydra-db/selfgraph/blob/main/docs/backends.md)
- HydraDB store specifics:
  - Each node or edge row must fit in one Bolt message, capped at 2 MiB (minus 64 KiB).
  - Setting `GRAPH_WAL_FLUSH_INTERVAL_MS=1` on the server reduces write-ack latency (default 10 ms).
  - Raw Cypher against SelfGraph's layout on HydraDB uses `(:Entity)-[r:RELATES]->(:Entity)` with `r.etype` and `n.sid`, not typed relationships.

  — [docs/backends.md](https://github.com/hydra-db/selfgraph/blob/main/docs/backends.md)
- SQLite store (main): about 0.9 MB on disk per 1,000 entities plus 1,000 relations, against about 11 MB for Kuzu. It runs in WAL mode, and a second writer waits 5 s, then raises `write_conflict`. It has no Cypher engine. — [docs/backends.md#sqlite](https://github.com/hydra-db/selfgraph/blob/main/docs/backends.md)
- Kuzu reserves 8 TB of virtual memory per open DB by default (pass `max_db_size`). Only one process can open it read-write. — [docs/backends.md](https://github.com/hydra-db/selfgraph/blob/main/docs/backends.md)
- CLI: `selfgraph --store neo4j --uri ... insert text "..." --source-id notes` and `selfgraph retrieve "..." --context-only`. `selfgraph mcp` serves the same API as MCP tools. — [README](https://github.com/hydra-db/selfgraph/blob/main/README.md)

### Inferences
- Keep one long-lived `SelfGraph` object per process for ingestion. HydraDB serialises writes across the database anyway, so parallel writer processes buy nothing and risk `write_conflict` retries.

### Gaps
- I did not read the full API reference (`docs/reference/index.md`). The method list above comes from the topic docs.

---

## 3. How text becomes a graph: levels, extraction, LLM providers, schema, entity resolution

### Takeaway
Text is split into 512-token chunks with 64-token overlap. With an LLM, each chunk goes through up to four structured-output passes: entities, relations, preferences and decisions. Without an LLM, extraction uses spaCy NER or a capitalised-word regex that links neighbouring names with `RELATED_TO`. Neither is useful for medical text, so **use an LLM plus a schema.** Any litellm provider works, including OpenAI-compatible local servers through `base_url`. The `level` setting (light/balanced/max) moves every capability between deterministic tiers and LLM tiers. Entity resolution ranges from exact match up to an LLM confirmation band.

### Cited Findings
- **What each level picks:**

  | Capability | light | balanced (default) | max |
  |---|---|---|---|
  | Extraction | regex | spaCy if installed, else regex | llm |
  | Resolution | exact | default | llm |
  | Contradictions | warn | warn | llm |
  | Seeds | bm25 | synonyms | embeddings with an `embedder=`, else synonyms |
  | Traversal | bfs | bfs | ppr |
  | Rerank | off | off | embeddings with an embedder, else lexical |

  `level="max"` raises `ValidationError` without an LLM. — [docs/tiers.md](https://github.com/hydra-db/selfgraph/blob/main/docs/tiers.md)
- "Passing `llm=` turns on LLM extraction only. Every other LLM tier is opt-in." Tiers cascade: a higher tier sees only the cases the lower tiers could not decide. `max_tier="balanced"` "guarantees no LLM or embedder call from the built-in tiers". `graph.tiers` and `result.tiers` report which tier ran. — [docs/tiers.md](https://github.com/hydra-db/selfgraph/blob/main/docs/tiers.md); [README](https://github.com/hydra-db/selfgraph/blob/main/README.md)
- **Chunking:** "Text is split into chunks of up to 512 tokens with a 64-token overlap." Without tiktoken, a token is estimated at about 4 characters. `chunking="markdown"` keeps chunks within a section and records a heading path (`section`) on each chunk. — [docs/inserting.md#chunking](https://github.com/hydra-db/selfgraph/blob/main/docs/inserting.md)
- **LLM passes.** There is one call "per chunk per enabled pass". The default concurrency is 4 chunks, "each running four calls". Passes can be switched off with `llm_tasks={"preferences":{"enabled":False},"decisions":{"enabled":False}}`, and each pass can get its own model. — [docs/tiers.md#model-backed-tasks](https://github.com/hydra-db/selfgraph/blob/main/docs/tiers.md); [docs/inserting.md](https://github.com/hydra-db/selfgraph/blob/main/docs/inserting.md)
- The pass output models are:
  - `EntitiesOut`: type, name, aliases
  - `RelationsOut`: from_entity, type, to_entity, properties, event_time
  - `PreferencesOut`
  - `DecisionsOut`

  You can pass your own `llm` client (any object with an async `generate(system=, user=, output=)`) or your own `extractor=`. — [docs/inserting.md](https://github.com/hydra-db/selfgraph/blob/main/docs/inserting.md)
- **Extraction guards** that matter for medical text:
  - An extracted entity name with **more than six words is dropped**, along with every relation that names it.
  - A name given two entity types in one document is dropped.
  - Names without a letter (such as `42`) are dropped.
  - The regex pass types every entity `Thing` and only finds runs of capitalised words.

  — [docs/inserting.md](https://github.com/hydra-db/selfgraph/blob/main/docs/inserting.md)
- **Providers.** "This needs the `llm` extra. Any litellm provider works. For an OpenAI-compatible server, set `base_url` with `provider="openai"`." The key comes from `api_key`, from `SELFGRAPH_LLM_API_KEY`, or from the provider's own variable.
  - `LLMConfig` defaults: temperature 0, max_retries 3, timeout 120 s, concurrency 4.
  - Gemini runs in JSON mode with no temperature.
  - Anthropic models that reject a forced tool call (e.g. `claude-sonnet-5-5`) get `tool_choice: auto`.
  - "Models that take no sampling parameters are sent no temperature."

  — [docs/inserting.md#with-an-llm](https://github.com/hydra-db/selfgraph/blob/main/docs/inserting.md)
- Source code: the `LLMConfig` fields are `provider, model, api_key, base_url, temperature=0.0, max_retries, timeout, concurrency`. The litellm call passes `drop_params=True`. — [src/selfgraph/models.py](https://github.com/hydra-db/selfgraph/blob/main/src/selfgraph/models.py); [src/selfgraph/llm/base.py](https://github.com/hydra-db/selfgraph/blob/main/src/selfgraph/llm/base.py)
- A `Provider` object can bundle `generate`, `embed` and `rerank` for a self-hosted gateway. `build_provider(chat, retrieval, retrieval)` composes one. — [docs/providers.md](https://github.com/hydra-db/selfgraph/blob/main/docs/providers.md)
- **Schema.** "Its catalogs go into the LLM prompt, so `insert.text` prefers your types," and every write is checked against it. `schema_mode` sets how strict that check is (`off` still uses the catalog; `strict` enforces). Entity types can carry `synonyms` and `definitions`. Relations can carry `from.max_count` cardinality, which drives `contradiction="supersede"`. — [docs/schema.md](https://github.com/hydra-db/selfgraph/blob/main/docs/schema.md); [README](https://github.com/hydra-db/selfgraph/blob/main/README.md)
- Custom `prompts` (per pass, with `system`, `user` containing `{text}`, and `version`) and per-pass `instructions` are supported. — [docs/inserting.md#custom-prompts](https://github.com/hydra-db/selfgraph/blob/main/docs/inserting.md)
- "Not built yet: ontology-guided extraction, community traversal, evolving entity summaries, text-to-Cypher and text-to-SQL modules, OWL and RDF interop." — [docs/tiers.md](https://github.com/hydra-db/selfgraph/blob/main/docs/tiers.md)
- **Entity resolution** modes are `exact`, `default`, `fuzzy` and `llm`:
  - `default` merges on alias or name match after NFC normalisation and case-folding (confidence 0.95).
  - `fuzzy` also merges same-type names whose lexical similarity is at least 0.92.
  - `llm` asks the model only about pairs in the band `(0.8, 0.92)`, with `max_questions=3`.

  Merges are recorded and reversible (`unmerge`). `selfgraph maintenance duplicate-entities` finds stored duplicates. — [docs/resolution.md](https://github.com/hydra-db/selfgraph/blob/main/docs/resolution.md)
- Re-inserting changed text under the same `source_id` creates a new version. `replace_source=True` retires facts the new text no longer states. `insert.sync({...})` re-extracts only changed sources. — [docs/inserting.md](https://github.com/hydra-db/selfgraph/blob/main/docs/inserting.md)

### Inferences
- Medical terms are often lowercase multi-word phrases ("constraint-induced movement therapy", "botulinum toxin type A"). The regex and spaCy tiers will largely miss or mistype them. Use LLM extraction with a schema, for example:
  - entity types: Condition, Intervention, Outcome/Measure, Population, BodyRegion, Drug, Guideline/Study
  - relation types: TREATS, IMPROVES, CONTRAINDICATED_FOR, MEASURED_BY, RECOMMENDED_BY, STUDIED_IN

  Add synonyms such as "stroke" = "CVA". Watch for the six-word name limit on long drug or procedure names.
- Switch off the `preferences` and `decisions` passes for a medical corpus. They model agent memory and roughly double the LLM calls.
- Reasoning-style OpenAI models that reject a `temperature` argument should be safe, because litellm runs with `drop_params=True` and SelfGraph already skips temperature for models without sampling parameters. **Not verified for any specific model id; run a one-chunk smoke test first.**

### Gaps
- I did not measure the actual prompt token count per pass. `src/selfgraph/extraction/prompts.py` is about 7.9 KB for all passes.
- No documented support for PDF parsing. `ParsedDocument.media_type` is always `text/plain`, so PDF-to-text conversion has to happen before ingestion.

---

## 4. Retrieval: seeding, traversal, parameters, result contents, provenance and citations

### Takeaway
`graph.retrieve(query)` works in three steps:
1. It seeds entities by BM25, optionally adding schema synonyms or your embedder.
2. It walks up to `depth` hops by BFS, DFS or personalised PageRank.
3. It assembles a token-budgeted context of up to six source passages plus graph records.

The result carries the seeds, the subgraph (entities and relations), the rendered `context`, ordered `context_records`, and with `numbered=True` an `evidence` list you can cite as `[n]`. `check_citations` checks the answer against that evidence without an LLM. Every answer can therefore show **source passages (chunk ids) and the graph relations** used. An explicit path between two entities comes from `find_path`, which Mermaid or DOT renderers can draw.

### Cited Findings
- Parameters with defaults:

  | Parameter | Default | Notes |
  |---|---|---|
  | `query` | | or `entity_ids=` instead |
  | `strategy` | by level | "bfs", "dfs" or "ppr" |
  | `depth` | 3 | |
  | `k` | 20 | seed entities |
  | `max_nodes` | 200 | |
  | `budget_tokens` | 3000 | |
  | `as_of`, `known_at` | None | |
  | `seeds` | by level | "bm25", "synonyms" or "embeddings" |
  | `skip_hubs` | False | |
  | `numbered` | False | |
  | `rerank` | by level | "off", "lexical" or "embeddings" |

  — [docs/retrieval.md#parameters](https://github.com/hydra-db/selfgraph/blob/main/docs/retrieval.md)
- Result fields:
  - `reason`: `None`, `empty_graph`, `no_seeds_matched` or `no_visible_context`
  - `query`, `strategy`
  - `seeds`: `{id, score, entity}`
  - `subgraph`: entities, relations, preferences, decisions
  - `context`
  - `context_records`: `{kind, id, text, labels, n}`
  - `hubs`: entities with 50 or more relations
  - `conflicts`
  - `evidence`: only with `numbered`
  - `tiers`

  — [docs/retrieval.md](https://github.com/hydra-db/selfgraph/blob/main/docs/retrieval.md)
- "Passages come only from `insert.text` calls made with a `source_id`. A graph built with `insert.facts` returns relation and entity lines but no passages." — [docs/retrieval.md](https://github.com/hydra-db/selfgraph/blob/main/docs/retrieval.md)
- Prompt format: passage lines start `SOURCE | ` (with a `[section: …]` line for markdown chunking). Graph lines look like `GRAPH | Ann -[WORKS_AT]-> Acme` and can carry `[certified]`, `[conflict]` or `(via hub)` labels. The `context_format` options are `prompt`, `compact`, `markdown`, `json`, or a custom callable. — [docs/retrieval.md#context-format](https://github.com/hydra-db/selfgraph/blob/main/docs/retrieval.md)
- **Citations.** `numbered=True` numbers each record (`SOURCE #1 | …`, `GRAPH #2 | …`) and fills `result.evidence` with `{n, kind, id, text}`. `kind` is one of passage, relation, preference, decision or entity, and `id` is a chunk id for passages. `await graph.check_citations(answer, result)` returns:
  - `ok`
  - `unknown`: cited numbers that are not in the evidence
  - `uncited`: sentences
  - `unsupported`: sentences whose capitalised or numeric terms are not in their cited records

  It "checks names and numbers, not meaning". — [docs/retrieval.md#citing-the-context](https://github.com/hydra-db/selfgraph/blob/main/docs/retrieval.md)
- How it works:
  1. Seed. A query also scores every source passage, "so a fact held only in passage text is quoted even when no entity names it".
  2. Traverse.
  3. Assemble. Passages are ordered by relevance and graph records by distance or rank.

  — [docs/retrieval.md#how-it-works](https://github.com/hydra-db/selfgraph/blob/main/docs/retrieval.md)
- Source constants: `_MAX_PASSAGES = 6` and `_PASSAGE_BUDGET_PERCENT = 60`, so at most 6 passages and 60% of the token budget. The RRF constant is 60 and the passage cache holds 20,000 entries. The reranking docs agree: "Passages stay before graph records and keep their 60% share." — [src/selfgraph/retrieval.py](https://github.com/hydra-db/selfgraph/blob/main/src/selfgraph/retrieval.py); [docs/retrieval.md#reranking](https://github.com/hydra-db/selfgraph/blob/main/docs/retrieval.md)
- Embedding seeds: you pass any object with an async `embed(texts)`, and "SelfGraph ships no embedder". Each entity's vector is stored in an `EntityEmbedding` node. Matching is **brute-force cosine over every entity**, and the top `k` are fused with BM25 by reciprocal rank fusion. Embedding rerank embeds the query and every record on each call, with no cache. — [docs/retrieval.md#seeding-tiers](https://github.com/hydra-db/selfgraph/blob/main/docs/retrieval.md)
- Path and neighbourhood tools:
  - `graph.neighbors(id, depth=1..4, direction, types, limit)`
  - `graph.find_path(from_id, to_id, max_depth<=4)`, which returns `steps` of `{relation, direction, entity}`
  - `neighbors_mermaid(result)` and `neighbors_dot(result)` render either result

  — [docs/retrieval.md#navigating-the-graph](https://github.com/hydra-db/selfgraph/blob/main/docs/retrieval.md)
- `graph.search(query, types=, kinds=, k=)` returns ranked entity and passage hits. A passage hit carries `source_id`, `source_version` and `text`. — [docs/retrieval.md#search](https://github.com/hydra-db/selfgraph/blob/main/docs/retrieval.md)
- `check_answerable(question)` is an LLM-free check that the graph holds the question's terms. It returns `missing` terms. — [README](https://github.com/hydra-db/selfgraph/blob/main/README.md); [docs/trust.md](https://github.com/hydra-db/selfgraph/blob/main/docs/trust.md)
- Seeding limits:
  - Diacritics are not folded (`Zoe` misses `Zoë`).
  - A query of only stopwords finds no seeds.
  - Any query word of three or more letters that is a substring of a name seeds that entity.

  — [docs/maintainers/retrieval.md](https://github.com/hydra-db/selfgraph/blob/main/docs/maintainers/retrieval.md)
- Cost: "Seeding scores every entity, with no cap". The first query builds an in-memory seed index, and the index is skipped above 200,000 entities. "A query also reads every source version and its chunks once… so that cost grows linearly with the stored text." — [docs/maintainers/retrieval.md](https://github.com/hydra-db/selfgraph/blob/main/docs/maintainers/retrieval.md)
- Chunk id format: `f"{source_version}:chunk:{index}"`, where `source_version = "sv:" + hash(source_id, content_hash)`. The source id cannot be read back from a chunk id. — [src/selfgraph/ids.py](https://github.com/hydra-db/selfgraph/blob/main/src/selfgraph/ids.py)

### Inferences
- **"Answer with graph path and source passages"** can be built entirely from the SDK:
  - Passages: `evidence` items with `kind="passage"`.
  - Graph records: `kind="relation"` items and `result.subgraph.relations`.
  - Path diagram: `find_path` between the top seed and the answer entity, drawn with `neighbors_mermaid` or `neighbors_dot`.

  To show the document name for each passage, keep an app-side map from source version to source id and title, built from each `InsertResult`, or look it up through `graph.search(..., kinds=["passage"])`.
- The six-passage cap is hard-coded. For long clinical guidelines, raise `budget_tokens`. If more passages are needed, combine SelfGraph context with a separate passage retriever (section 7).
- `ppr` (PageRank traversal) is available with `strategy="ppr"` without `level="max"`, so it needs no LLM.

### Gaps
- Retrieval latency on HydraDB at 10k–100k entities is not documented.
- I did not confirm whether `check_citations` is reliable on medical abbreviations. The docs say "Dr." ends a sentence, which suggests abbreviations are a weak point.

---

## 5. Versioning: as_of, known_at, diff

### Takeaway
SelfGraph is bitemporal:
- `as_of` asks what was true at time T, using `event_time`.
- `known_at` asks what the graph held at time T.
- `valid_from`/`valid_to` query a range.
- `graph.diff(since, until)` lists stored changes, and `timeline()` orders them.

Facts are never physically overwritten by superseding: retired versions keep `invalidated_at` and `invalidated_by`.

### Cited Findings
- `retrieve`, `search`, `neighbors` and `find_path` all accept `as_of` and `known_at`. `as_of` accepts a datetime, ISO text such as `2021-06`, or a relative value such as `7d`. A record's effective time is its `event_time` if set, else `created_at`. — [docs/retrieval.md#as-of-a-point-in-time](https://github.com/hydra-db/selfgraph/blob/main/docs/retrieval.md)
- `contradiction="supersede"` with `max_count: 1` makes a newer fact retire the older one. The README example returns Globex now and Acme `as_of="2021-06-01"`. — [README](https://github.com/hydra-db/selfgraph/blob/main/README.md)
- `graph.diff(since, until=None, entity=None, limit=, cursor=)` returns these lists: entities_created, relations_added, relations_revised, relations_retired, relations_certified, preferences_*, decisions_*, entities_merged/unmerged, source_versions_added, entities_deleted, relations_deleted. Its stated limitation is "Entity edits are not visible." — [docs/retrieval.md#changes-between-known-times](https://github.com/hydra-db/selfgraph/blob/main/docs/retrieval.md)
- `export_snapshot()` / `import_snapshot()` back up a full history. `export_facts()` exports only current state. `drop_namespace()` deletes a namespace. — [docs/retrieval.md](https://github.com/hydra-db/selfgraph/blob/main/docs/retrieval.md)

### Inferences
- For a medical corpus, set `event_time` to each guideline's publication date. You can then demo "what the 2016 guideline recommended" against "current guidance", with superseded recommendations retired under a `max_count` rule or the LLM contradiction tier. That makes a strong pitch visual, but it needs a schema with cardinality rules to trigger.

### Gaps
- None material.

---

## 6. Built-in evaluation, benchmarks and examples

### Takeaway
SelfGraph ships an **agent benchmark harness** that compares three conditions: a document-tools baseline, a hand-built gold graph, and a graph SelfGraph extracted with an LLM. It uses an LLM judge and can be adapted to a medical QA set. It also ships seven runnable examples. I found no published result numbers in the repo. HydraDB's own benchmark repos target DB performance and a hosted-API RAG comparison, not SelfGraph.

### Cited Findings
- `benchmarks/agent`:
  - Conditions are `baseline` (list/read/search documents), `graph` (gold `facts.json`) and `extracted` (SelfGraph extraction).
  - It reports accuracy with a 95% interval, a paired comparison with the baseline, wall time, tokens, cost and tool calls.
  - It defaults to 3 repeats and 200 distractor documents, with a judge from another model family.
  - Run it with `python benchmarks/agent/run.py --model provider/model --judge provider/other-model --audit 30`, and pass `--estimate` first for a cost estimate.
  - It uses Kuzu and `contradiction="supersede"`. Not run in CI.

  — [benchmarks/agent/README.md](https://github.com/hydra-db/selfgraph/blob/main/benchmarks/agent/README.md)
- Other benchmarks: `benchmarks/code` (code-index resolution accuracy) and `benchmarks/fuzzy_resolution.py`. — [selfgraph repo tree](https://github.com/hydra-db/selfgraph/tree/main/benchmarks)
- Examples:
  - `quickstart.py`
  - `extract_from_text.py` (spaCy)
  - `sync_quickstart.py`
  - `with_llm.py` (LLM plus a Bolt backend)
  - `read_at_time.py`
  - `supersede_fact.py`
  - `resolve_entities.py`

  TypeScript equivalents are in `typescript/examples`. — [examples/README.md](https://github.com/hydra-db/selfgraph/blob/main/examples/README.md)
- `hydra-db/hydradb-bench` is a DeepEval-based framework comparing HydraDB's hosted recall API (`full_recall`, `recall_preferences`, `boolean_recall`) with Supermemory. It ingests documents, retrieves, generates grounded answers with an OpenAI model, scores with DeepEval, and writes JSON/HTML/CSV reports. Its README clones from `github.com/usecortex/hydradb-bench`. — [hydradb-bench README](https://github.com/hydra-db/hydradb-bench)
- The org also has `enterpriserag-bench-hydradb`, described as a "Reproducible harness and published artifacts for HydraDB on EnterpriseRAG-Bench (88.7 official protocol, 500 questions)". It concerns the hosted product, not the OSS DB. `hydra-db/benchmark` is the DB performance harness, with results on [hydra-db.github.io/benchmark](https://hydra-db.github.io/benchmark/). — [hydra-db org](https://github.com/hydra-db); [HydraDB README](https://github.com/hydra-db/hydradb/blob/main/README.md)

### Inferences
- The fastest evaluation path is to copy the SelfGraph agent-benchmark pattern, or simply DeepEval as `hydradb-bench` does, onto a set of about 30–50 rehab questions with gold answers. Run vector-RAG against SelfGraph retrieval with the same answer model and a different-family judge.

### Gaps
- No published SelfGraph benchmark numbers were found in the repo or the release notes.

---

## 7. Vector search: does SelfGraph or HydraDB provide it?

### Takeaway
**The OSS stack does not include a vector index.** SelfGraph is "no vector store" by design. It can optionally score **entities, not passages**, by brute-force cosine with an embedder you supply, and it can rerank context records by embedding. HydraDB OSS documents no vector or ANN search. **Build the vector-RAG baseline separately**, for example with FAISS or numpy over the same chunks and the same embedding model. Separately, the hosted **HydraDB Cloud** API (`hydradb-sdk`) does semantic, keyword and graph hybrid recall. It is a different product from the OSS graph DB.

### Cited Findings
- SelfGraph: "No vector store. Retrieval walks the graph from keyword matches… Embeddings are optional." — [README](https://github.com/hydra-db/selfgraph/blob/main/README.md)
- SelfGraph embeddings seed tier: "SelfGraph ships no embedder… Every query still scores every entity by brute force, so cost grows with the graph." Passages are scored by BM25, not by embeddings. Rerank `embeddings` reorders records using your embedder. — [docs/retrieval.md](https://github.com/hydra-db/selfgraph/blob/main/docs/retrieval.md)
- HydraDB OSS: a search of README, USING-HYDRADB, cypher-compat, architecture and CHANGELOG for "vector", "embedding", "knn" and "hnsw" returned no matches. The supported query surface is an OpenCypher subset plus `algo.SPpaths/SSpaths/MSpaths/degree`. — [cypher-compat.md](https://github.com/hydra-db/hydradb/blob/main/cypher-compat.md); [USING-HYDRADB.md](https://github.com/hydra-db/hydradb/blob/main/USING-HYDRADB.md)
- Conflicting third-party claim: a tool-directory listing says users can "combine graph traversal with vector search and BM25". This likely describes the hosted product. — [Toolify listing](https://www.toolify.ai/tool/hydradb-oss); contradicted for the OSS repo by [cypher-compat.md](https://github.com/hydra-db/hydradb/blob/main/cypher-compat.md)
- HydraDB Cloud docs say: "HydraDB's recall is not a vector search. It's a multi-stage pipeline that combines metadata filtering, semantic and keyword retrieval, graph traversal, and personalized ranking." The quickstart uses `pip install "hydradb-sdk>=2,<3"`, an API key from dashboard.hydradb.com, `client.context.ingest(type="knowledge", ...)` and `client.query(...)`. — [mintlify-docs core-concepts.mdx](https://github.com/hydra-db/mintlify-docs/blob/main/get-started/core-concepts.mdx); [mintlify-docs v2 quickstart](https://github.com/hydra-db/mintlify-docs/blob/main/get-started/v2/quickstart.mdx)

### Inferences
- Baseline recipe:
  1. Chunk with SelfGraph's own `chunk_text(text, max_tokens=512, overlap_tokens=64)` from `selfgraph.extraction` so both systems see identical chunks.
  2. Embed with one model.
  3. Use FAISS `IndexFlatIP` or a numpy dot-product search.

  The same embedder object can be passed to SelfGraph as `embedder=` for a fair "graph + embeddings" variant. — chunk API from [docs/inserting.md#chunking](https://github.com/hydra-db/selfgraph/blob/main/docs/inserting.md)
- If the hackathon sponsor expects "HydraDB" to mean the hosted API, that path gives vector-plus-graph out of the box but needs an account or API key. Confirm with the organisers which HydraDB is meant.

### Gaps
- I did not check the pricing or free tier for HydraDB Cloud.

---

## 8. HydraDB (OSS): what it is, Docker recipe, ports, versions, Cypher subset, Bolt/HTTP, resources, Windows caveats, benchmarks

### Takeaway
HydraDB is a Rust, object-store-native distributed graph database. Storage is SlateDB on S3-compatible or local storage, it uses GraphBLAS for traversal, and it speaks Neo4j Bolt 5.x plus an HTTP JSON/NDJSON API. For local development, run `ghcr.io/hydra-db/hydradb:0.5.0` with `CLOUD_PROVIDER=local`. It listens on Bolt 7687, HTTP 8443 and admin 9090, and the bearer token goes in the Bolt password. SelfGraph needs **0.5.0 or later**. The Cypher dialect is a narrow subset (see the bullets below). SelfGraph hides all of this behind its API, but it matters if you write raw Cypher.

### Cited Findings
- **What it is.** "An object-store-native distributed graph database written in Rust. It pairs durable graph storage on SlateDB with snapshot-consistent OpenCypher queries, GraphBLAS traversal, Neo4j-compatible Bolt, and an HTTPS query API." Query nodes (`graph-node`) and indexers (`graph-indexer`) hold only disposable cache. — [README](https://github.com/hydra-db/hydradb/blob/main/README.md)
- **Docker recipe** (README, Linux/macOS shell):
  ```bash
  mkdir -p .hydradb/store
  printf '%s\n' 'local-development-token-32-bytes' > .hydradb/auth-token
  docker run -d --name hydradb \
    -p 127.0.0.1:7687:7687 -p 127.0.0.1:8443:8443 -p 127.0.0.1:9090:9090 \
    -v "$PWD/.hydradb/store:/data" \
    -v "$PWD/.hydradb/auth-token:/run/secrets/auth-token:ro" \
    -e CLOUD_PROVIDER=local -e LOCAL_PATH=/data \
    -e GRAPH_NAMESPACE=default -e GRAPH_ID=default \
    -e GRAPH_CELL_ID=cell-0 -e GRAPH_CELLS=cell-0 -e GRAPH_NODE_ID=node-0 \
    -e GRAPH_ADVERTISED_BOLT_ADDR=127.0.0.1:7687 \
    -e GRAPH_BOLT_NODE_ADDRESSES=node-0=127.0.0.1:7687 \
    -e GRAPH_AUTH_TOKEN_FILE=/run/secrets/auth-token -e GRAPH_ALLOW_PLAINTEXT=true \
    ghcr.io/hydra-db/hydradb:latest
  curl -fsS http://127.0.0.1:9090/readyz && echo READY
  ```
  "Use `0.5.0` or later: a `0.4.x` node can abort with `has overflowed its stack`… unless you pass `-e RUST_MIN_STACK=33554432`." The container runs as uid 10001, and "Docker Desktop maps bind-mount ownership for you." The image is published for linux/amd64 and linux/arm64. — [README](https://github.com/hydra-db/hydradb/blob/main/README.md)
- **Ports.**
  - Bolt: `127.0.0.1:7687`
  - HTTP: `127.0.0.1:8443`, with `POST /v1/graphs/{graph_id}/query`, `.../queries/{query_id}/cancel` and `GET /healthz`
  - Admin: `127.0.0.1:9090`, with `GET /readyz` (200, empty body) and `/metrics`

  Auth is a bearer token, sent over Bolt as the password with any username. — [USING-HYDRADB.md](https://github.com/hydra-db/hydradb/blob/main/USING-HYDRADB.md)
- **Bolt from Python:**
  ```python
  GraphDatabase.driver("bolt://127.0.0.1:7687", auth=("neo4j", TOKEN))
  ```
  Use `session(database="default")`, where the graph id is `default`. Prefer `neo4j://` against a cluster. — [USING-HYDRADB.md](https://github.com/hydra-db/hydradb/blob/main/USING-HYDRADB.md)
- **HTTP query body:** `{"cell_id":"cell-0","query":"...","parameters":{...}}`. `cell_id` is mandatory, and a wrong one gives an opaque HTTP 500. Paging uses `page_size` (default 1024, max 4096) and must be re-sent on every page. `next_cursor` is consuming, so page fetches are not retryable. Unknown fields are silently ignored. — [USING-HYDRADB.md](https://github.com/hydra-db/hydradb/blob/main/USING-HYDRADB.md)
- **Supported Cypher:** MATCH, OPTIONAL MATCH, WHERE (comparisons, IN, IS NULL), RETURN (properties and aggregates count/sum/avg/collect, DISTINCT, ORDER BY, SKIP, LIMIT), pass-through WITH, CREATE, MERGE (on id, no ON CREATE/ON MATCH), SET, REMOVE, DELETE, DETACH DELETE, UNWIND batches through a parameter, UNION, and `CALL algo.*`. — [cypher-compat.md](https://github.com/hydra-db/hydradb/blob/main/cypher-compat.md)
- **Not supported:**
  - `RETURN *`, and expressions or arithmetic in RETURN
  - returning a path binding (use `algo.SPpaths ... YIELD path`)
  - undirected patterns, and patterns with more than one relationship type
  - unbounded `*`
  - aliasing or filtering in WITH
  - DISTINCT inside an aggregate
  - `min`/`max`
  - `ENDS WITH`/`CONTAINS`
  - multiple statements per request
  - edgeless node CREATE or MERGE outside the UNWIND batch form
  - unanchored MATCH

  — [cypher-compat.md](https://github.com/hydra-db/hydradb/blob/main/cypher-compat.md); [USING-HYDRADB.md](https://github.com/hydra-db/hydradb/blob/main/USING-HYDRADB.md)
- **Transactions** are auto-commit only. Bolt `BEGIN`/`COMMIT`/`ROLLBACK` are rejected. Batches are capped at 1024 items. Queries run under budgets (scanned edges, rows, bytes, deadline), and "Fewer rows than expected may mean a budget was hit". — [USING-HYDRADB.md](https://github.com/hydra-db/hydradb/blob/main/USING-HYDRADB.md)
- **Engines:** `GRAPH_CYPHER_ENGINE=legacy|experimental|datafusion`, default `legacy`. **Read consistency:** `causal` (default) or `strong`; use bookmarks for read-your-writes. — [USING-HYDRADB.md](https://github.com/hydra-db/hydradb/blob/main/USING-HYDRADB.md)
- **0.5.0 changelog:** owned relationship sets, write-latency breakdown, stuck-write stage reporting, and bounded relationship expansion. — [CHANGELOG](https://github.com/hydra-db/hydradb/blob/main/CHANGELOG.md)
- **Unreleased fix #318, NOT in 0.5.0:** with `CLOUD_PROVIDER=local`, a node killed while holding the writer lease, "or that took longer to stop than `docker stop` allows, could not write again: every write failed with `PutMode::Update not yet implemented by LocalFileSystem`". Also unreleased: the image now defaults to `RUST_MIN_STACK=33554432`. — [CHANGELOG](https://github.com/hydra-db/hydradb/blob/main/CHANGELOG.md)
- **Building from source** needs Rust 1.99+, libcypher-parser and SuiteSparse GraphBLAS, on Ubuntu/WSL or macOS. No native Windows build instructions exist. — [README](https://github.com/hydra-db/hydradb/blob/main/README.md)
- **SelfGraph's auto-started local node** (main branch):
  - Uses the image `ghcr.io/hydra-db/hydradb:0.5.0` and a container named `selfgraph-hydradb-<port>`.
  - Takes a port from 21000–29999, hashed from the project folder path.
  - Writes a random 64-character token into the project's `.hydradb` folder.
  - Waits up to 60 seconds for startup.

  — [docs/backends.md#the-local-hydradb-node](https://github.com/hydra-db/selfgraph/blob/main/docs/backends.md)
- **Benchmarks:** the DB performance harness is [hydra-db/benchmark](https://github.com/hydra-db/benchmark), with published results on [hydra-db.github.io/benchmark](https://hydra-db.github.io/benchmark/). — [README](https://github.com/hydra-db/hydradb/blob/main/README.md)
- **Open HydraDB issues** relevant to correctness and throughput (open on 13 Dec 2026):
  - [#438](https://github.com/hydra-db/hydradb/issues/438): a failed DELETE still deletes relationships
  - [#371](https://github.com/hydra-db/hydradb/issues/371): multi-hop traversal may return deleted relationships when CSC indexes lag
  - [#343](https://github.com/hydra-db/hydradb/issues/343): "A single edge insert performs 10 point reads and 3 scans sequentially while holding the writer lane"
  - [#342](https://github.com/hydra-db/hydradb/issues/342): "Write pipeline admission is hard-coded to 16 pending durable writes, which caps write throughput"
  - [#348](https://github.com/hydra-db/hydradb/issues/348): EXPLAIN executes the statement, including writes
  - [#378](https://github.com/hydra-db/hydradb/issues/378), [#379](https://github.com/hydra-db/hydradb/issues/379), [#380](https://github.com/hydra-db/hydradb/issues/380): Cypher correctness bugs

  — [HydraDB issues](https://github.com/hydra-db/hydradb/issues)

### Inferences
- **Windows / Docker Desktop:**
  - The README recipe is bash, so translate it for PowerShell: `${PWD}` in place of `$PWD`, backtick line continuation, and no `chmod`. Running it from Git Bash or WSL works as written.
  - Put the store directory inside the WSL filesystem, or use a named Docker volume. HydraDB does many small file writes and renames, and Windows bind mounts through WSL2 are slow and have different rename semantics.
  - Always run `docker stop -t 60 hydradb`, not a kill, so 0.5.0 never hits the #318 lease bug. If it does happen, delete the store directory and re-ingest. Plan for this: keep `export_snapshot()` backups.
- **Write speed:** SelfGraph serialises writes per database on HydraDB, issue #343 reports a costly single-edge write path, and 0.5.0 waits for a WAL flush (10 ms default) per write ack. HydraDB ingestion will therefore probably be slower than SQLite or Kuzu. Set `GRAPH_WAL_FLUSH_INTERVAL_MS=1`. If ingest is the bottleneck, build on SQLite or Kuzu and copy into HydraDB with `export_snapshot` and `import_snapshot`, or `selfgraph migrate` on main.

### Gaps
- No documented minimum RAM/CPU/disk for a single local node.
- I did not run the container on this machine.
- No official Windows statement exists, beyond "Docker Desktop maps bind-mount ownership".

---

## 9. Ingest throughput and cost for about 1–5 million tokens

### Takeaway
Nothing in the repo documents throughput or cost. From the documented chunking and pass structure, I estimate **about 2,200 chunks per 1M corpus tokens**. With only the entity and relation passes enabled, that is **about 4,500 LLM calls and roughly 5M input tokens per 1M corpus tokens**. For 5M tokens, multiply by 5: about 22k calls and about 25M input tokens. Rate limits and HydraDB write serialisation will set the wall-clock time. **All numbers in this section are inferred.**

### Cited Findings
- Chunks are 512 tokens with 64 tokens of overlap. — [docs/inserting.md#chunking](https://github.com/hydra-db/selfgraph/blob/main/docs/inserting.md)
- There is one call per chunk per enabled pass, and four passes by default. Concurrency defaults to 4 chunks, so up to 16 calls are in flight. — [docs/tiers.md](https://github.com/hydra-db/selfgraph/blob/main/docs/tiers.md); [docs/inserting.md](https://github.com/hydra-db/selfgraph/blob/main/docs/inserting.md)
- Calls are retried on 408, 409, 429 and 5xx, honouring `Retry-After` when it asks for less than 60 seconds. — [docs/inserting.md](https://github.com/hydra-db/selfgraph/blob/main/docs/inserting.md)
- `prompts.py`, which holds all the extraction prompt templates, is 7,931 bytes. — [src/selfgraph/extraction/prompts.py](https://github.com/hydra-db/selfgraph/blob/main/src/selfgraph/extraction/prompts.py)
- The agent benchmark has an `--estimate` flag that prints a cost estimate before any model call. — [benchmarks/agent/README.md](https://github.com/hydra-db/selfgraph/blob/main/benchmarks/agent/README.md)

### Inferences
- Arithmetic:
  - Stride is 448 tokens, so 1M tokens gives about 2,232 chunks and 5M gives about 11,160.
  - With 2 passes, that is about 4,460 calls (1M) or about 22,300 calls (5M). With 4 passes it doubles.
  - Assume about 1,100 input tokens per call: chunk (512) + system prompt (about 500) + schema catalog. Input is then about 4.9M tokens (1M corpus) or about 25M (5M corpus).
  - Assume 150–400 output tokens per call. Output is then about 0.7–1.8M (1M corpus) or about 3.5–9M (5M corpus).
  - Multiply by your chosen model's per-million-token prices.
- **Time:** at an assumed 5 s per call, with 8 calls in flight (2 passes × 4 chunks), 1M tokens takes about 45 minutes. Raising `concurrency` to 16 brings that to about 12 minutes if rate limits allow. For 5M tokens, expect hours.
- **Recommendation:** ingest a curated 0.3–1M-token subset with LLM extraction, and use a cheap, fast model for extraction. A larger corpus can still be indexed for passages and the vector baseline.
- Many short documents get little help from in-document chunk concurrency. Batch small documents, or run several `insert.text` coroutines at once: extraction may overlap while writes serialise. **Unverified.**

### Gaps
- No measured SelfGraph or HydraDB ingest throughput.
- Whether concurrent `insert.text` calls on one graph object overlap their extraction phases is not documented.

---

## 10. SelfGraph open issues and known bugs

### Takeaway
SelfGraph is very active, with dozens of bugs filed and fixed on 11–12 Dec 2026 alone, so `main` changes daily. There were few open issues on 13 Dec. The relevant open ones concern the auto-started local HydraDB node and redaction.

### Cited Findings
- Open [#1207](https://github.com/hydra-db/selfgraph/issues/1207): "concurrent starts of the local HydraDB node can fail, and a port hash collision strands a project".
- Open [#1254](https://github.com/hydra-db/selfgraph/issues/1254): "a custom redact pattern with a backreference masks nothing in Python, so the secret is stored".
- Open [#1262](https://github.com/hydra-db/selfgraph/issues/1262): contributor install omits the Kuzu driver.
- Fixed on main but **after 0.3.0**, so they affect PyPI users:
  - [#1259](https://github.com/hydra-db/selfgraph/issues/1259): `check_answerable` reported not_answerable when only passage text held the terms
  - [#1256](https://github.com/hydra-db/selfgraph/issues/1256): an LLM provider added about 5 s to every Python CLI command
  - [#1238](https://github.com/hydra-db/selfgraph/issues/1238): CRLF or BOM created new source versions. This matters on Windows.
  - [#1226](https://github.com/hydra-db/selfgraph/issues/1226): Python stored nothing, with no warning, when an LLM reply missed the pass's list
  - [#1182](https://github.com/hydra-db/selfgraph/issues/1182): concurrent HydraDB writers exceeded max_count and lost merges
  - [#1218](https://github.com/hydra-db/selfgraph/issues/1218): `replace_source` with the same text and fewer facts kept the dropped fact current

  — [selfgraph issues](https://github.com/hydra-db/selfgraph/issues?q=is%3Aissue)

### Inferences
- **#1238 (CRLF) and #1226 (silent empty extraction) are Windows and LLM-relevant bugs present in 0.3.0.** They argue for installing from a pinned recent `main` commit rather than PyPI 0.3.0, or for normalising line endings to LF before inserting on 0.3.0.

### Gaps
- I did not review closed issues before #1172 or the GitHub Discussions.

---

## 11. Official hackathon starter kits, templates, blogs and Discord

### Takeaway
**I found no official SelfGraph or HydraDB hackathon starter kit or template repo.** The hydra-db organisation has the SDK examples, the agent benchmark, `hydradb-bench`, and many agent-memory plugins (MCP, CLI, LangChain, CrewAI, n8n). Earlier HydraDB hackathons ran on Luma and Internshala in May–August 2026. Discord is the official support channel, but it is not indexable.

### Cited Findings
- The hydra-db org repos include:
  - selfgraph and hydradb
  - hydradb-mcp, hydradb-cli and hydradb-claude-code
  - plugins for Cursor, Codex, OpenCode, LangChain, CrewAI and n8n
  - hydradb-bench, benchmark and enterpriserag-bench-hydradb
  - mintlify-docs
  - forks of FalkorDB and slatedb
  - graphify

  None is a hackathon starter. — [github.com/hydra-db](https://github.com/hydra-db)
- Discord invite: `discord.gg/HcBKJHXmnu`, linked from both READMEs. — [SelfGraph README](https://github.com/hydra-db/selfgraph/blob/main/README.md); [HydraDB README](https://github.com/hydra-db/hydradb/blob/main/README.md)
- Past HydraDB events (from search-engine summaries, not verified on the pages):
  - "Hack Hydra 2026": open-source hackathon, about 12–20 Aug 2026, with tracks on enterprise context/ontology, code graphs and agent memory — [Internshala](https://internshala.com/competitions/hack-hydra-2026-hydradb-10000-prize-pool/)
  - Connectors, Docs, and MCP & CLI hackathons, and "WikiThon" — [Luma connectors](https://luma.com/m84ocwqq); [Luma MCP & CLI](https://luma.com/h038glzk); [Luma WikiThon](https://luma.com/6pybuh79)
- Blog content is on dev.to under `hydra_db_blogs`, e.g. "best graph databases for GraphRAG" and a "company brain" agent tutorial. — [dev.to GraphRAG post](https://dev.to/hydra_db_blogs/best-graph-databases-graphrag-5298); [dev.to company brain](https://dev.to/hydra_db_blogs/build-company-brain-ai-agents-5hha)
- HydraDB Cloud docs include an Agent Integration Guide at `docs.hydradb.com/AGENTS.md` and cookbooks (support agent, chief of staff, competitive intelligence, personal assistant, Cursor, Glean). — [mintlify-docs llms.txt](https://github.com/hydra-db/mintlify-docs/blob/main/llms.txt)
- `USING-HYDRADB.md` is written to be handed to a coding agent ("Hand this file to a coding agent"). Likewise, SelfGraph ships `SKILL.md` and `AGENTS.md`. — [USING-HYDRADB.md](https://github.com/hydra-db/hydradb/blob/main/USING-HYDRADB.md); [selfgraph repo](https://github.com/hydra-db/selfgraph)

### Inferences
- Give the team's coding agent `USING-HYDRADB.md` and SelfGraph's `SKILL.md` and `docs/retrieval.md`. They are the most complete reference material.

### Gaps
- I could not access the Discord FAQ.
- Nothing was found about a hackathon starting 13 Dec 2026 or its rules. Ask the organisers whether "HydraDB" means the OSS graph DB or the hosted Cloud API.

---

## 12. Fastest working path: ingest a medical corpus, query it, answer with graph path and source passages

### Takeaway
Use SelfGraph (pinned), with an LLM for extraction and a small rehab schema. Store in HydraDB 0.5.0 in Docker, or on Kuzu or SQLite first if HydraDB gives trouble. Ingest each document with `insert.text(source_id=..., chunking="markdown", event_time=...)`. Answer from `retrieve(numbered=True)`, validate with `check_citations`, and render `find_path` as Mermaid. Build the FAISS/numpy baseline over the same chunks. The steps below are assembled from cited APIs. **The end-to-end script itself is untested.**

### Cited Findings
The recipe relies on these documented APIs:
- `HydraDBStore`, `LLMConfig`, `insert.text(source_id, event_time, metadata, chunking)`, `llm_tasks`, `schema` — [docs/backends.md](https://github.com/hydra-db/selfgraph/blob/main/docs/backends.md); [docs/inserting.md](https://github.com/hydra-db/selfgraph/blob/main/docs/inserting.md); [docs/tiers.md](https://github.com/hydra-db/selfgraph/blob/main/docs/tiers.md); [docs/schema.md](https://github.com/hydra-db/selfgraph/blob/main/docs/schema.md)
- `retrieve(numbered=True)`, `evidence`, `check_citations`, `find_path`, `neighbors_mermaid`, `search` (passage hits carry `source_id`) — [docs/retrieval.md](https://github.com/hydra-db/selfgraph/blob/main/docs/retrieval.md)
- `export_snapshot` / `import_snapshot` for moving between stores — [docs/retrieval.md](https://github.com/hydra-db/selfgraph/blob/main/docs/retrieval.md)

### Inferences
**Step 0. Environment (Windows 11, Python 3.12, Docker Desktop).**
```powershell
py -3.12 -m venv .venv; .\.venv\Scripts\Activate.ps1
pip install "selfgraph[llm,tokenizer,kuzu]==0.3.0" faiss-cpu numpy
# or, for SQLiteStore and the post-0.3.0 fixes: pip install "selfgraph[llm,tokenizer] @ git+https://github.com/hydra-db/selfgraph@<pinned-commit>"
New-Item -ItemType Directory -Force .hydradb\store | Out-Null
Set-Content -Encoding ascii .hydradb\auth-token 'local-development-token-32-bytes'
docker run -d --name hydradb -p 127.0.0.1:7687:7687 -p 127.0.0.1:8443:8443 -p 127.0.0.1:9090:9090 `
  -v "${PWD}\.hydradb\store:/data" -v "${PWD}\.hydradb\auth-token:/run/secrets/auth-token:ro" `
  -e CLOUD_PROVIDER=local -e LOCAL_PATH=/data -e GRAPH_NAMESPACE=default -e GRAPH_ID=default `
  -e GRAPH_CELL_ID=cell-0 -e GRAPH_CELLS=cell-0 -e GRAPH_NODE_ID=node-0 `
  -e GRAPH_ADVERTISED_BOLT_ADDR=127.0.0.1:7687 -e GRAPH_BOLT_NODE_ADDRESSES=node-0=127.0.0.1:7687 `
  -e GRAPH_AUTH_TOKEN_FILE=/run/secrets/auth-token -e GRAPH_ALLOW_PLAINTEXT=true `
  -e RUST_MIN_STACK=33554432 -e GRAPH_WAL_FLUSH_INTERVAL_MS=1 ghcr.io/hydra-db/hydradb:0.5.0
curl.exe -fsS http://127.0.0.1:9090/readyz
```
- Two cautions on this recipe:
  - `printf '%s\n'` in the README writes a trailing newline. I assume the server trims the token. If auth fails, write the token without a newline.
  - Always stop the container with `docker stop -t 60 hydradb` (issue #318).

**Step 1. Schema and graph.**
```python
schema = {"entities": [
   {"name": "Condition", "synonyms": ["disorder", "diagnosis"]},
   {"name": "Intervention", "synonyms": ["therapy", "treatment", "exercise"]},
   {"name": "Outcome", "synonyms": ["measure", "scale", "score"]},
   {"name": "Drug"}, {"name": "BodyRegion"}, {"name": "Population"}, {"name": "Guideline"}],
 "relations": [
   {"type": "TREATS", "from": {"types": ["Intervention","Drug"]}, "to": {"types": ["Condition"]}},
   {"type": "IMPROVES", "from": {"types": ["Intervention"]}, "to": {"types": ["Outcome"]}},
   {"type": "CONTRAINDICATED_FOR", "from": {"types": ["Intervention","Drug"]}, "to": {"types": ["Condition","Population"]}},
   {"type": "MEASURED_BY", "from": {"types": ["Condition","Outcome"]}, "to": {"types": ["Outcome"]}},
   {"type": "RECOMMENDED_BY", "from": {"types": ["Intervention"]}, "to": {"types": ["Guideline"]}}]}
graph = SelfGraph(
   store=HydraDBStore("bolt://127.0.0.1:7687", auth=("neo4j", TOKEN)),
   llm=LLMConfig(provider="openai", model="<cheap-fast-model>", concurrency=8),
   schema=schema, schema_mode="warn",
   llm_tasks={"preferences": {"enabled": False}, "decisions": {"enabled": False}},
   instructions={"entities": "Extract clinical entities; keep names to at most six words; use canonical clinical names."})
```
- The exact schema field names should be checked against `docs/schema.md` "Defining one".

**Step 2. Ingest.**
- Convert PDFs to markdown or text first.
- Normalise line endings to LF, because 0.3.0 has the CRLF bug #1238.
- For each document: `res = await graph.insert.text(text, source_id=doc_id, chunking="markdown", event_time=pub_date, metadata={"title": ..., "url": ...})`.
- Record `res` source-version ids in a `{source_version → doc_id/title}` map.
- Log `res.warnings` for `extraction_partial_failure`.
- Take `await graph.export_snapshot()` checkpoints.

**Step 3. Query.**
```python
r = await graph.retrieve(q, numbered=True, depth=2, k=20, budget_tokens=4000, rerank="lexical")
```
- Prompt the answer model with `r.context` and the instruction "cite [n] for every sentence; answer only from context".
- Then run `report = await graph.check_citations(answer, r)`.
- **Graph path:** relations in `r.subgraph.relations` / `evidence` with `kind=="relation"`. Draw `neighbors_mermaid(await graph.find_path(r.seeds[0].id, <answer entity id>))`.
- **Source passages:** `evidence` with `kind=="passage"`. Map each chunk id prefix (`sv:…`) to a document title through the Step 2 map.
- Return `r.reason` when it is not None (`no_seeds_matched`, etc.) as a "not in corpus" answer. Optionally pre-check with `check_answerable`.

**Step 4. Vector baseline.**
- Use `selfgraph.extraction.chunk_text(text, max_tokens=512, overlap_tokens=64)` on the same documents.
- Embed the chunks, search them with FAISS `IndexFlatIP`, and answer with the same model and prompt.
- Evaluate both systems on one question set with an LLM judge, following the `benchmarks/agent` design.

**Fallbacks:**
- If HydraDB ingestion is slow or the lease bug appears, switch the store to `KuzuStore("rehab.kuzu")` (0.3.0) or `SQLiteStore` (main). The API is the same. Import the snapshot into HydraDB for the final demo.
- If extraction quality is poor, pass curated facts with the text (`insert.text(text, source_id=..., facts=...)`) for the key guidelines.

### Gaps
- None of these scripts was executed during research.
- Schema JSON field names beyond the README examples (`name`, `synonyms`, `definitions`, relation `type`/`from`/`to`/`max_count`) should be checked against `docs/schema.md` before use.
- Whether `InsertResult` exposes the source-version id under a field named `source_version` was not confirmed for `insert.text`. It is confirmed for `insert.sync` entries.
