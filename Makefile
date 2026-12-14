# NeuroSense Graph: graph RAG (SelfGraph + HydraDB) vs vector RAG on GraphRAG-Bench medical, and the rehab app.
# `make eval` reruns every number in runs/RESULTS.md. LLM answers, judge-free reranker scores and embeddings are
# cached in runs/cache, so a rerun is fast and cheap.

PY      ?= $(if $(wildcard .venv/Scripts/python.exe),.venv/Scripts/python.exe,.venv/bin/python)
ARMS    ?= vector vector_sent fusion_rrf
comma   := ,
empty   :=
space   := $(empty) $(empty)

.PHONY: setup hydradb-up hydradb-down hydradb-reset data graph snapshot tune retrieval answers score report eval final \
        rehab-kb rehab-demo app test

setup:                         ## pipeline env + the benchmark evaluator's own env (its pinned langchain)
	python3 -m venv .venv && $(PY) -m pip install -r requirements.txt
	python3 -m venv .venv-eval && .venv-eval/bin/python -m pip install -r requirements-eval.txt

hydradb-up:                    ## HydraDB 0.5.0 on loopback 17687/18443/19090
	@test -f .hydradb/auth-token || (mkdir -p .hydradb/store && python3 -c "import secrets;print(secrets.token_hex(16))" > .hydradb/auth-token)
	docker compose up -d
	@for i in $$(seq 1 40); do curl -fsS http://127.0.0.1:19090/readyz >/dev/null 2>&1 && echo READY && exit 0; sleep 3; done; exit 1

hydradb-down:                  ## always a gentle stop (60 s), never kill
	docker compose stop -t 60

hydradb-reset:                 ## HydraDB 0.5.0 issue #318: after a restart, writes to an existing local store fail
	docker compose stop -t 60
	mv .hydradb/store .hydradb/store-$$(date +%Y%m%d-%H%M%S) && mkdir -p .hydradb/store
	$(MAKE) hydradb-up

data:                          ## pinned benchmark files + shared chunks
	$(PY) -m ng data
	$(PY) -m ng chunks

graph: hydradb-up data         ## SelfGraph LLM extraction of the corpus into HydraDB (resumable), then the snapshot
	$(PY) -m ng build-graph
	$(MAKE) snapshot

snapshot:                      ## export the HydraDB graph once for in-memory PPR (data/snapshot.json)
	$(PY) -c "from ng.ppr import export_snapshot; export_snapshot()"

tune:                          ## retrieval recall on the DEV split only: the only place settings were chosen
	$(PY) -m ng retrieval --arm $(subst $(space),$(comma),$(ARMS)) --split dev

retrieval: data                ## evidence recall on the TEST split, no LLM
	$(PY) -m ng retrieval --arm $(subst $(space),$(comma),$(ARMS)) --split test

answers: data
	@for arm in $(ARMS); do $(PY) -m ng answer --arm $$arm --split test || exit 1; done

score:                         ## strict scorer (the benchmark's metric, silent failures fixed: ng/strict_eval.py)
	$(PY) -m ng.score --strict $(foreach a,$(ARMS),$(a)_test)

report:
	ARMS="$(ARMS)" $(PY) -m ng.report

eval: retrieval answers score report   ## every number in runs/RESULTS.md

final: data                    ## the shipped answer settings (prompt v2 + one retry on refusals), 600-question test sample
	@for arm in fusion_rrf vector; do ANSWER_PROMPT=v2 ANSWER_RETRY=1 $(PY) -m ng answer --arm $$arm --split test --limit 600 || exit 1; done
	$(PY) -m ng.score --strict fusion_rrf_v2_retry_n600_test vector_v2_retry_n600_test

rehab-kb: hydradb-up           ## curated rehab knowledge base -> HydraDB namespace rehab_kb
	$(PY) -c "import asyncio; from rehab import graph; print(asyncio.run(graph.build_kb()))"

rehab-demo: rehab-kb           ## synthetic patient's reports -> SelfGraph -> HydraDB namespace patient_demo
	$(PY) -c "import asyncio,json; from rehab import graph; d=json.load(open('rehab/demo/demo_patient.json')); print(asyncio.run(graph.ingest_patient('demo', d['reports'], replace=True)))"

app: rehab-kb                  ## http://127.0.0.1:8765
	$(PY) -m rehab.app

test:
	$(PY) -m pytest -q -p no:cacheprovider tests
