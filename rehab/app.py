"""
NeuroSense Graph: report upload -> HydraDB patient graph (SelfGraph) -> webcam baseline -> evidence-backed rehab plan.

  python -m rehab.app          http://127.0.0.1:8765

Patients: "demo" (synthetic, ships with the repo) and any patient folder under data/cases/ (git-ignored, local only).
"""
from __future__ import annotations

import base64
import json
import re
from pathlib import Path

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from ng import config

from . import graph, kb, public_demo
from .plan import make_plan

HERE = Path(__file__).parent
CASES = config.DATA / "cases"
DEMO = HERE / "demo" / "demo_patient.json"
PID = re.compile(r"^[a-z0-9_]{1,32}$")

app = FastAPI(title="NeuroSense Graph")
public_demo.install(app)
app.mount("/static", StaticFiles(directory=HERE / "static"), name="static")


def _path(pid: str) -> Path:
    if not PID.match(pid):
        raise HTTPException(400, "patient id: lowercase letters, digits, underscore")
    return DEMO if pid == "demo" else CASES / pid / "reports.json"


def _load(pid: str) -> dict:
    p = _path(pid)
    if not p.exists():
        raise HTTPException(404, f"no patient {pid}")
    return json.loads(p.read_text(encoding="utf-8"))


@app.get("/")
def index():
    return FileResponse(HERE / "static" / "index.html")


@app.get("/api/patients")
def patients():
    out = [{"id": "demo", "label": "Demo patient (synthetic)", "reports": len(_load("demo")["reports"])}]
    if CASES.exists() and not public_demo.enabled():
        for d in sorted(CASES.iterdir()):
            f = d / "reports.json"
            if f.exists():
                out.append({"id": d.name, "label": f"{d.name} (private, local only)",
                            "reports": len(json.loads(f.read_text(encoding='utf-8'))["reports"])})
    return out


@app.get("/api/patients/{pid}")
def patient(pid: str):
    return _load(pid)


class Report(BaseModel):
    name: str
    day: int = 0
    kind: str = "clinic"
    text: str


@app.post("/api/patients/{pid}/reports")
def add_report(pid: str, r: Report):
    if pid == "demo":
        raise HTTPException(400, "the demo patient is read-only; create a new patient id")
    p = _path(pid)
    d = json.loads(p.read_text(encoding="utf-8")) if p.exists() else {"patient": pid, "reports": []}
    d["reports"].append(r.model_dump())
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(d, indent=1, ensure_ascii=False), encoding="utf-8")
    return {"reports": len(d["reports"])}


OCR_PROMPT = (
    "Transcribe this medical report into plain text. Replace the patient's name, relatives' names, ID numbers, "
    "phone numbers, addresses, dates of birth, and doctors' names with [removed]. Keep every finding, diagnosis, drug "
    "and dose, and every lab or vital value. Write [unclear] for any word you cannot read; never guess a drug name."
)


@app.post("/api/ocr")
async def ocr(file: UploadFile = File(...)):
    """Draft transcription of a report photo. The image goes to the OpenAI API: the UI asks for consent first, and a
    person must check the draft before it is saved."""
    from openai import OpenAI

    raw = await file.read()
    if len(raw) > 8_000_000:
        raise HTTPException(413, "image over 8 MB")
    b64 = base64.b64encode(raw).decode()
    client = OpenAI(api_key=config.openai_key())
    resp = client.chat.completions.create(
        model=config.LLM_MODEL, temperature=0, max_tokens=1200,
        messages=[{"role": "user", "content": [
            {"type": "text", "text": OCR_PROMPT},
            {"type": "image_url", "image_url": {"url": f"data:{file.content_type or 'image/jpeg'};base64,{b64}"}}]}])
    return {"draft": resp.choices[0].message.content or "", "needs_review": True}


@app.post("/api/patients/{pid}/ingest")
async def ingest(pid: str):
    from . import engine

    d = _load(pid)
    out = await graph.ingest_patient(pid, d["reports"], replace=True)
    engine.forget(pid)
    return out


@app.delete("/api/patients/{pid}/graph")
async def erase(pid: str):
    from . import engine

    engine.forget(pid)
    return await graph.erase_patient(pid)


class PlanIn(BaseModel):
    baseline: dict = {}
    answers: dict = {}


@app.post("/api/patients/{pid}/plan")
async def plan(pid: str, body: PlanIn):
    d = _load(pid)
    return await make_plan(pid, d["reports"], body.baseline, body.answers)


class AskIn(BaseModel):
    question: str


@app.post("/api/patients/{pid}/ask")
async def ask_q(pid: str, body: AskIn):
    from .ask import ask

    return await ask(pid, body.question[:500], _load(pid)["reports"])


@app.on_event("startup")
async def warm():
    """Load the search models once so the first question is not a cold start."""
    try:
        async with graph.open_ns(graph.KB_NAMESPACE, graph.KB_SCHEMA) as g:
            await g.search("warm up", k=1, kinds=["entity"])
    except Exception:  # noqa: BLE001 - the app still starts; HydraDB may be down
        pass
    # build the demo patient's graph in the background, so the first question does not pay for it and the server
    # accepts requests meanwhile (a question asked before it is ready waits on the same lock)
    import asyncio

    from . import engine

    async def build():
        try:
            await engine.engine("demo", _load("demo")["reports"])
        except Exception:  # noqa: BLE001
            pass

    app.state.warm_task = asyncio.create_task(build())


@app.post("/api/kb/build")
async def kb_build():
    return await graph.build_kb()


@app.get("/api/kb")
def kb_summary():
    return {"exercises": {k: {**v} for k, v in kb.EXERCISES.items()},
            "measurements": {k: v[0] for k, v in kb.MEASUREMENTS.items()},
            "studies": kb.EVIDENCE, "precautions": {k: {"name": v[0], "rule": v[1]} for k, v in kb.PRECAUTIONS.items()}}


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="127.0.0.1", port=8765)
