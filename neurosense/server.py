"""
=============================================================================
 REHAB AI — FastAPI Backend Server
=============================================================================

 Endpoints:
   POST   /api/scan/upload         Upload brain MRI, classify stroke type
   GET    /api/hand/reference     The patient's healthy-hand reference (finger bend per pose)
   PUT    /api/hand/reference     Replace it; no poses clears it
   POST   /api/scan/analyze/{id}   Get detailed analysis of uploaded scan
   POST   /api/session/start       Start a new rehab session
   GET    /api/session/{id}        Get session status
   POST   /api/session/{id}/end    End session and save results
   GET    /api/sessions            List all sessions (history)
   POST   /api/voice/generate      Pre-generate all voice phrases
   GET    /api/voice/status        Check which phrases are cached
   GET    /api/voice/play/{key}    Serve a cached voice file
   GET    /api/patient             Get patient profile
   POST   /api/patient             Update patient profile
   GET    /api/patient/progress-state   What carries into the next session (eased poses, next difficulty)
   PUT    /api/patient/progress-state   Replace it after a session
   GET    /api/patient/consent     The consent text in force and this patient's agreement
   POST   /api/patient/consent     Give or withdraw consent
   GET    /api/patient/export      Everything stored about this patient, as one JSON file
   POST   /api/patient/delete      Delete everything stored about this patient (asks for a typed confirmation)
   GET    /api/patient/access-log  Who changed or read this patient's records, and when
   GET    /api/admin/audit         The audit trail (admins)
   POST   /api/client-error        A browser error report (logged, no patient data)
   POST   /api/rehab/recommend     AI-driven exercise plan + difficulty for next session
   POST   /api/rehab/log           Log a completed session as rehab training data
   GET    /api/rehab/progress      Neuroplasticity progress summary across sessions
   WS     /ws/session/{id}         Real-time session updates

 Run:
   py -3 server.py
   or: uvicorn server:app --reload --port 8000
=============================================================================
"""
from __future__ import annotations

import json
import secrets
import shutil
import threading
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Annotated, Any, Literal

import uvicorn
from contextlib import asynccontextmanager
from fastapi import Depends, FastAPI, File, Header, HTTPException, Query, Request, UploadFile, WebSocket
from fastapi.concurrency import run_in_threadpool
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, Response
from pydantic import BaseModel, Field

import assistant
import auth
import consent
import observability
import clinic
import settings
import storage
from gesture_constants import EXERCISE_IDS, GESTURE_IDS

# -- Paths -------------------------------------------------------------------
BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
SCANS_DIR = DATA_DIR / "scans"  # uploaded scan images; their records live in the store
VOICE_DIR = DATA_DIR / "voice_cache"

for d in [SCANS_DIR, VOICE_DIR]:
    d.mkdir(parents=True, exist_ok=True)

IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".bmp", ".tif", ".tiff", ".webp"}
MAX_UPLOAD_BYTES = 25 * 1024 * 1024

# -- Storage (files, or PostgreSQL when DATABASE_URL is set; connects lazily) --
store: storage.Store = storage.make_store()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    if settings.get("RAG_WARMUP", "1") != "0":
        assistant.warm_up_in_background()  # loads the embedding model so the first question is not slow
    yield
    store.close()


# -- App ---------------------------------------------------------------------
app = FastAPI(title="Rehab AI", version="2.0", lifespan=lifespan)

# With "*" any website open in the same browser could read this API (and patient data) from localhost.
# Origins come from CORS_ORIGINS; behind nginx the app is same-origin and needs none.
ALLOWED_ORIGINS = settings.cors_origins()
app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_credentials=False,
    allow_methods=["GET", "POST", "PUT"],
    allow_headers=["Content-Type", "X-Patient-Id"],
)


observability.init_sentry()


@app.middleware("http")
async def _observe(request, call_next):
    rid = observability.request_id(request.headers.get("x-request-id"))
    request.state.request_id = rid
    start = time.perf_counter()
    try:
        response = await call_next(request)
    except Exception as exc:  # anything an endpoint did not handle: log it fully, tell the browser only the id
        route = getattr(request.scope.get("route"), "path", request.url.path)
        observability.log_exception(rid, route, exc)
        response = JSONResponse(status_code=500, content={"detail": "Something went wrong on the server.", "request_id": rid})
    response.headers["X-Request-ID"] = rid
    if request.url.path.startswith("/api/") and request.url.path != "/api/health":
        user = getattr(request.state, "user", None)
        observability.log(
            "request", rid=rid, method=request.method,
            route=getattr(request.scope.get("route"), "path", "unmatched"),
            status=response.status_code, ms=round((time.perf_counter() - start) * 1000, 1),
            role=getattr(user, "role", None),
        )
    return response


@app.middleware("http")
async def _security_headers(request, call_next):
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    # Patient data must not sit in browser or proxy caches. Generated audio is not personal and may be cached.
    if request.url.path.startswith("/api/") and not request.url.path.startswith("/api/voice/"):
        response.headers["Cache-Control"] = "no-store"
    return response


# What the audit trail records: every request that changes data, logins and logouts, and reads that pull a patient's
# records out in bulk. Not recorded: the many live score updates during a session (the session start and end are),
# the stateless plan recommendation, and voice. Request bodies are never recorded.
AUDITED_READS = {"/api/report/pdf", "/api/patient/export", "/api/admin/audit", "/api/clinic/overview"}
NOT_AUDITED = {"/api/session/{session_id}/update", "/api/rehab/recommend", "/api/voice/tts", "/api/voice/generate",
               "/api/client-error"}


@app.middleware("http")
async def _audit(request, call_next):
    response = await call_next(request)
    route = request.scope.get("route")
    path = getattr(route, "path", None)
    if not path or not path.startswith("/api/") or path in NOT_AUDITED:
        return response
    if request.method == "GET" and path not in AUDITED_READS:
        return response
    user = getattr(request.state, "user", None)
    entry = {
        "actor_id": getattr(user, "id", None),
        "actor_role": getattr(user, "role", None),
        "action": f"{request.method} {path}",
        "patient_id": getattr(request.state, "patient_id", None) or getattr(user, "patient_id", None),
        "status": response.status_code,
        "detail": {**getattr(request.state, "audit_detail", {}), "request_id": getattr(request.state, "request_id", None)},
    }
    try:
        await run_in_threadpool(store.add_audit, entry)
    except Exception as e:  # an audit failure must never break the request; it is reported on the console
        print(f"[audit] could not record {entry['action']}: {e}")
    return response


class RateLimiter:
    """Small in-memory sliding-window limit per client. Enough for one server process; not shared between replicas."""

    def __init__(self, limit: int, window_seconds: float) -> None:
        self.limit, self.window = limit, window_seconds
        self._hits: dict[str, list[float]] = {}
        self._lock = threading.Lock()

    def check(self, key: str) -> None:
        now = time.monotonic()
        with self._lock:
            hits = [t for t in self._hits.get(key, []) if now - t < self.window]
            if len(hits) >= self.limit:
                self._hits[key] = hits
                retry = int(self.window - (now - hits[0])) + 1
                raise HTTPException(429, "Too many requests. Please wait and try again.", headers={"Retry-After": str(retry)})
            hits.append(now)
            self._hits[key] = hits

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()


UPLOAD_LIMIT = RateLimiter(limit=30, window_seconds=60)   # each upload runs the CNN
TTS_LIMIT = RateLimiter(limit=40, window_seconds=600)     # each uncached phrase costs ElevenLabs credits


def _client(request: Request) -> str:
    return request.client.host if request.client else "unknown"


@app.exception_handler(storage.StoreUnavailable)
async def _store_unavailable(_request, exc: storage.StoreUnavailable):
    print(f"[server] storage unavailable: {exc}")
    return JSONResponse(status_code=503, content={"detail": "Database unavailable. Please try again shortly."})


# AUTH_MODE=off skips login entirely. It exists for local experiments and the older test suites; never use it on a
# server anyone else can reach.
AUTH_MODE = (settings.get("AUTH_MODE") or "required").strip().lower()
if AUTH_MODE not in ("required", "off"):
    raise SystemExit("[server] AUTH_MODE must be 'required' or 'off'")
if AUTH_MODE == "off":
    print("[server] WARNING: AUTH_MODE=off. Login is disabled and every request acts as an administrator.")
DEV_USER = auth.User(id="dev", email="dev@localhost", role="admin", display_name="Local developer")
# Presentation-only patient account. Its random token lives only for this server process, is kept in an HttpOnly
# cookie, and deliberately has no staff/admin access. Set ALLOW_GUEST_LOGIN=0 when the demo button is not wanted.
ALLOW_GUEST_LOGIN = settings.get("ALLOW_GUEST_LOGIN", "1") != "0"
GUEST_USER = auth.User(
    id="guest", email="guest@demo.local", role="patient", display_name="Guest Demo", patient_id=storage.DEFAULT_PATIENT,
)
GUEST_TOKEN = secrets.token_urlsafe(32)
COOKIE_SECURE = settings.get("COOKIE_SECURE") == "1"  # set to 1 when the site is served over HTTPS
# Health-data endpoints refuse work until the patient agreed to the consent text in force (consent.py).
REQUIRE_CONSENT = settings.get("REQUIRE_CONSENT", "1") != "0"

if settings.is_production():
    _problems = settings.production_problems()
    if _problems:
        raise SystemExit("[server] APP_ENV=production, but:\n  - " + "\n  - ".join(_problems))


def current_user(request: Request) -> auth.User:
    user = _identify(request)
    request.state.user = user  # for the audit trail
    return user


def _identify(request: Request) -> auth.User:
    if AUTH_MODE == "off":
        return DEV_USER
    token = request.cookies.get(auth.COOKIE_NAME)
    if ALLOW_GUEST_LOGIN and token and secrets.compare_digest(token, GUEST_TOKEN):
        return GUEST_USER
    user = auth.resolve(store, token)
    if user is None:
        raise HTTPException(401, "Please log in.")
    return user


def require_role(*roles: str):
    def dependency(user: auth.User = Depends(current_user)) -> auth.User:
        if user.role not in roles:
            raise HTTPException(403, "Your account cannot do this.")
        return user
    return dependency


def current_patient(request: Request, user: auth.User = Depends(current_user),
                    x_patient_id: str | None = Header(default=None)) -> str:
    """
    The patient this request acts on. A patient account always gets its own record (the header is ignored);
    a therapist only their assigned patients; an admin anyone.
    """
    try:
        pid = auth.resolve_patient(store, user, x_patient_id)
    except ValueError as e:
        raise HTTPException(400, str(e))
    except auth.Forbidden as e:
        raise HTTPException(403, str(e))
    request.state.patient_id = pid  # for the audit trail
    return pid


def consented_patient(patient_id: str = Depends(current_patient)) -> str:
    """
    The patient, for endpoints that create or send health data (scans, sessions, the assistant): only once they agreed
    to the consent text in force. 403 with detail "consent_required" tells the website to show the consent screen.
    """
    if REQUIRE_CONSENT and not consent.is_current(store.get_consent(patient_id)):
        raise HTTPException(403, "consent_required")
    return patient_id

# -- Brain scan model (lazy-loaded) ------------------------------------------
_scan_model = None
_scan_metadata = None


def _resolve_scan_paths() -> tuple[Path, Path] | None:
    """Prefer models/brain_scan_classifier.* (v2), else legacy brain_scan_efficientnet_b0.*."""
    mdir = Path(settings.get("SCAN_MODEL_DIR") or BASE_DIR / "models")  # a container mounts the model elsewhere
    primary = mdir / "brain_scan_classifier.pt"
    meta_p = mdir / "brain_scan_classifier_meta.json"
    if primary.exists():
        return primary, meta_p
    legacy = mdir / "brain_scan_efficientnet_b0.pt"
    meta_l = mdir / "brain_scan_efficientnet_b0_meta.json"
    if legacy.exists():
        return legacy, meta_l
    return None


def _build_scan_classifier(arch: str, num_classes: int, dropout: float):
    """Must match train_brain_scan.build_classifier_model (Dropout + Linear head)."""
    import torch
    from torchvision import models

    arch = arch.lower().strip()
    if arch == "efficientnet_b2":
        m = models.efficientnet_b2(weights=None)
    elif arch == "efficientnet_b1":
        m = models.efficientnet_b1(weights=None)
    else:
        m = models.efficientnet_b0(weights=None)
    in_features = m.classifier[-1].in_features
    m.classifier = torch.nn.Sequential(
        torch.nn.Dropout(p=dropout, inplace=True),
        torch.nn.Linear(in_features, num_classes),
    )
    return m


def _load_scan_model():
    global _scan_model, _scan_metadata
    if _scan_model is not None:
        return

    resolved = _resolve_scan_paths()
    if resolved is None:
        print("[server] Brain scan model not found — scan classification disabled")
        # Keep class names available so placeholder results show real labels.
        meta_only = BASE_DIR / "models" / "brain_scan_classifier_meta.json"
        if _scan_metadata is None and meta_only.exists():
            _scan_metadata = json.loads(meta_only.read_text())
        return

    scan_path, meta_path = resolved

    try:
        import torch

        meta: dict[str, Any] = {}
        if meta_path.exists():
            meta = json.loads(meta_path.read_text())

        checkpoint = torch.load(
            str(scan_path), map_location="cpu", weights_only=False,
        )

        for key in ("img_size", "arch", "classifier_dropout", "n_classes"):
            if meta.get(key) is None and key in checkpoint:
                meta[key] = checkpoint[key]

        _scan_metadata = meta

        num_classes = int(meta.get("n_classes", checkpoint.get("n_classes", 7)))
        arch = str(meta.get("arch", checkpoint.get("arch", "efficientnet_b0")))
        dropout = float(meta.get("classifier_dropout", checkpoint.get("classifier_dropout", 0.35)))

        model = _build_scan_classifier(arch, num_classes, dropout)
        state = checkpoint["model_state_dict"]
        try:
            model.load_state_dict(state, strict=True)
        except Exception:
            model.load_state_dict(state, strict=False)
        model.eval()
        _scan_model = model
        print(f"[server] Brain scan model loaded: {arch} | {num_classes} classes | {scan_path.name}")
    except Exception as e:
        print(f"[server] Failed to load scan model: {e}")


def _api_to_legacy_stroke_name(api_prediction: str, raw_prediction: str | None) -> str:
    """Map compact API labels to legacy stroke_analysis keys."""
    if api_prediction == "Uncertain" and raw_prediction:
        api_prediction = raw_prediction
    m = {
        "Hemorrhagic": "Hemorrhagic Stroke",
        "Ischemic": "Ischemic Stroke",
        "Normal": "Normal",
        "Uncertain": "Normal",
        "Rejected": "Normal",
    }
    return m.get(api_prediction, api_prediction if "Stroke" in api_prediction else "Normal")


def _classify_scan(image_path: str) -> dict[str, Any]:
    """
    Brain scan: Part 1 pipeline (grayscale → 224 → CNN/dummy) + Part 2 rule-based region.
    Adds `classification` and `brain_region` payloads alongside legacy fields.
    """
    from ml.brain_scan_pipeline import (
        build_brain_region_for_prediction,
        is_likely_medical_image,
        run_classification,
    )

    import math

    ok_med, reason = is_likely_medical_image(image_path)
    if not ok_med:
        br = build_brain_region_for_prediction("Rejected", 0.0, image_path)
        return {
            "success": True,
            "predicted_class": "Rejected",
            "confidence": 0.0,
            "all_predictions": {},
            "entropy": 1.0,
            "classification": {
                "prediction": "Rejected",
                "confidence": 0.0,
                "top_predictions": [],
                "rejected": True,
                "reject_reason": reason,
            },
            "brain_region": br,
            "warning": f"Not analysed: {reason} Upload a head CT slice (JPEG or PNG).",
            "is_low_confidence": True,
            "stroke_analysis": _build_stroke_analysis("Normal", 0.0),
        }

    _load_scan_model()

    part = run_classification(image_path, _scan_model, _scan_metadata)
    api_pred = str(part["prediction"])
    conf = float(part["confidence"])
    raw_pred = part.get("raw_prediction")
    top_list = part.get("top_predictions", [])
    all_preds = {x["label"]: float(x["probability"]) for x in top_list}

    legacy = _api_to_legacy_stroke_name(api_pred, str(raw_pred) if raw_pred else None)
    br = build_brain_region_for_prediction(api_pred, conf, image_path)

    probs_vals = [float(x["probability"]) for x in top_list]
    if probs_vals:
        ent = -sum(p * math.log(p + 1e-10) for p in probs_vals)
        entropy_ratio = ent / math.log(len(probs_vals)) if len(probs_vals) > 1 else 0.0
    else:
        entropy_ratio = 0.0

    result: dict[str, Any] = {
        "success": True,
        "predicted_class": legacy,
        "confidence": round(conf, 4),
        "all_predictions": dict(sorted(all_preds.items(), key=lambda x: x[1], reverse=True)),
        "entropy": round(entropy_ratio, 4),
        "classification": {
            "prediction": api_pred,
            "confidence": conf,
            "top_predictions": top_list,
        },
        "brain_region": br,
    }
    notes: list[str] = []
    if part.get("calibrated"):
        result["classification"]["calibrated"] = True
        result["classification"]["p_stroke"] = round(float(part.get("p_stroke", 0.0)), 4)
    if part.get("screened_in"):
        result["classification"]["screened_in"] = True
        notes.append("Normal was slightly more likely, but not likely enough to rule out a stroke, so this is shown as a "
                     "possible stroke to be safe.")
    if part.get("uncertain"):
        result["classification"]["uncertain"] = True
        cutoff = int(round(100 * float(part.get("review_below", 0.7))))
        notes.append(f"Needs review: the model is less than {cutoff}% sure of this result. Have a clinician read the scan.")
        result["is_low_confidence"] = True
    if api_pred == "Normal":
        notes.append("A Normal result does not rule out a stroke: the model misses some strokes, often with high "
                     "confidence, and early ischemic strokes can be invisible on CT.")
    if notes:
        result["warning"] = " ".join(notes)
    if _scan_model is None:
        result["classification"]["backend"] = "dummy"
        base_w = result.get("warning", "")
        extra = " No trained scan model found — showing a placeholder result, not a diagnosis."
        result["warning"] = (base_w + extra).strip()

    # Real CV-based analysis (reads actual scan pixels) → fallback to hardcoded
    try:
        from brain_scan_analyzer import analyze_brain_scan
        result["stroke_analysis"] = analyze_brain_scan(image_path, legacy, conf)
    except Exception as e:
        print(f"[server] CV analyzer failed ({e}), using rule-based fallback")
        result["stroke_analysis"] = _build_stroke_analysis(legacy, conf)

    return result


def _build_stroke_analysis(predicted_class: str, confidence: float) -> dict[str, Any]:
    """Map predicted class to affected brain zones and neuroplasticity guidance."""

    STROKE_ZONE_DATA = {
        "Ischemic Stroke": {
            "stroke_type": "Ischemic",
            "description": "Blood clot blocks blood flow to a brain region, causing oxygen deprivation and tissue death in the affected vascular territory.",
            "affected_zones": [
                {
                    "zone": "Middle Cerebral Artery (MCA) Territory",
                    "region": "lateral",
                    "severity": 0.85,
                    "effects": [
                        "Contralateral hemiparesis (arm > leg)",
                        "Sensory loss on opposite side",
                        "Aphasia (if dominant hemisphere)",
                        "Spatial neglect (if non-dominant hemisphere)",
                    ],
                },
                {
                    "zone": "Frontal Lobe — Motor Cortex",
                    "region": "frontal",
                    "severity": 0.75,
                    "effects": [
                        "Voluntary movement impairment",
                        "Fine motor control deficit",
                        "Motor planning difficulty (apraxia)",
                    ],
                },
                {
                    "zone": "Parietal Lobe — Sensory Cortex",
                    "region": "parietal",
                    "severity": 0.60,
                    "effects": [
                        "Reduced proprioception",
                        "Tactile discrimination impairment",
                        "Difficulty with spatial awareness",
                    ],
                },
                {
                    "zone": "Basal Ganglia",
                    "region": "deep",
                    "severity": 0.45,
                    "effects": [
                        "Movement initiation problems",
                        "Bradykinesia",
                        "Muscle tone abnormalities",
                    ],
                },
            ],
            "neuroplasticity_targets": [
                "Repetitive task-specific training to strengthen surviving neural pathways",
                "Mirror therapy to activate ipsilateral motor cortex",
                "Constraint-induced movement therapy (CIMT) for affected limb",
                "Bilateral arm training for interhemispheric facilitation",
            ],
            "recovery_potential": "High — ischemic penumbra tissue can recover with early rehabilitation. Peak neuroplasticity window: first 3-6 months.",
        },
        "Hemorrhagic Stroke": {
            "stroke_type": "Hemorrhagic",
            "description": "Ruptured blood vessel causes bleeding into brain tissue, creating pressure damage and inflammation in deep brain structures.",
            "affected_zones": [
                {
                    "zone": "Basal Ganglia / Putamen",
                    "region": "deep",
                    "severity": 0.90,
                    "effects": [
                        "Severe contralateral hemiplegia",
                        "Movement coordination breakdown",
                        "Involuntary movements (dyskinesia)",
                    ],
                },
                {
                    "zone": "Internal Capsule",
                    "region": "deep",
                    "severity": 0.85,
                    "effects": [
                        "Dense motor pathway disruption",
                        "Pure motor or sensory stroke pattern",
                        "Corticospinal tract damage",
                    ],
                },
                {
                    "zone": "Thalamus",
                    "region": "deep",
                    "severity": 0.70,
                    "effects": [
                        "Contralateral sensory loss",
                        "Central post-stroke pain",
                        "Attention and memory deficits",
                    ],
                },
                {
                    "zone": "Frontal Lobe (secondary)",
                    "region": "frontal",
                    "severity": 0.40,
                    "effects": [
                        "Executive function impairment",
                        "Motor planning difficulty",
                        "Behavioral changes",
                    ],
                },
            ],
            "neuroplasticity_targets": [
                "Progressive resistance training for deep brain pathway activation",
                "Proprioceptive neuromuscular facilitation (PNF) patterns",
                "Rhythmic auditory stimulation for motor timing recovery",
                "Functional electrical stimulation (FES) assisted training",
            ],
            "recovery_potential": "Moderate — hemorrhagic strokes cause more initial damage but edema resolution allows significant recovery. Timeline: 6-12 months for major gains.",
        },
        "Stroke": {
            "stroke_type": "Stroke (Unspecified)",
            "description": "Brain tissue damage from disrupted blood supply. Further imaging may clarify the specific stroke subtype.",
            "affected_zones": [
                {
                    "zone": "Motor Cortex",
                    "region": "frontal",
                    "severity": 0.70,
                    "effects": [
                        "Contralateral weakness",
                        "Fine motor impairment",
                        "Movement initiation difficulty",
                    ],
                },
                {
                    "zone": "Sensory Cortex",
                    "region": "parietal",
                    "severity": 0.55,
                    "effects": [
                        "Sensory processing deficit",
                        "Proprioception impairment",
                    ],
                },
                {
                    "zone": "White Matter Tracts",
                    "region": "deep",
                    "severity": 0.50,
                    "effects": [
                        "Signal transmission disruption",
                        "Coordination deficits",
                    ],
                },
            ],
            "neuroplasticity_targets": [
                "Task-specific repetitive training",
                "Active range of motion exercises",
                "Bilateral coordination activities",
            ],
            "recovery_potential": "Variable — depends on stroke subtype and size. Early rehabilitation is critical.",
        },
        "Normal": {
            "stroke_type": "None",
            "description": "No stroke pathology detected. Brain scan appears normal.",
            "affected_zones": [],
            "neuroplasticity_targets": [],
            "recovery_potential": "N/A — no stroke detected.",
        },
    }

    DEFAULT_ANALYSIS = {
        "stroke_type": "Non-stroke Condition",
        "description": f"Detected: {predicted_class}. This is not a primary stroke classification.",
        "affected_zones": [],
        "neuroplasticity_targets": [
            "Consult neurologist for condition-specific rehabilitation plan",
        ],
        "recovery_potential": "Varies by condition — specialist evaluation recommended.",
    }

    analysis = STROKE_ZONE_DATA.get(predicted_class, DEFAULT_ANALYSIS)
    return {
        **analysis,
        "predicted_class": predicted_class,
        "confidence": round(confidence, 4),
    }


def _dashboard_view(session: dict[str, Any]) -> dict[str, Any]:
    """Adds the field names the Dashboard reads (id, date, duration_minutes, exercises...) to a session."""
    cfg = session.get("config") or {}
    return {
        **session,
        "id": session["session_id"],
        "date": session.get("started_at"),
        "duration_minutes": round((session.get("duration_seconds") or 0) / 60, 1),
        "exercises": cfg.get("exercises", []),
        "difficulty": cfg.get("difficulty"),
        "affected_hand": cfg.get("affected_hand"),
        "avg_match": session.get("avg_match", 0.0),
    }


# -- Models ------------------------------------------------------------------

class PatientProfile(BaseModel):
    name: str = Field("", max_length=200)
    age: int = Field(0, ge=0, le=130)
    affected_side: str = Field("right", max_length=20)
    condition: str = Field("", max_length=500)
    therapist: str = Field("", max_length=200)
    notes: str = Field("", max_length=5000)

class MoveSuggestion(BaseModel):
    finger: Literal["thumb", "index", "middle", "ring", "pinky"]
    moves: list[Literal[tuple(GESTURE_IDS)]] = Field(min_length=1, max_length=5)  # type: ignore[valid-type]


class NextMoves(BaseModel):
    suggestions: list[MoveSuggestion] = Field(default_factory=list, max_length=5)


class ProgressState(BaseModel):
    """What carries into the next session. Poses back at full level are left out; an empty body clears it."""
    pose_levels: dict[Literal[tuple(EXERCISE_IDS)], Literal[1, 2]] = Field(  # type: ignore[valid-type]
        default_factory=dict, max_length=60
    )
    # clean sessions in a row per pose: two step it up the progression ladder (website/src/lib/poseLadder.ts)
    pose_streaks: dict[Literal[tuple(EXERCISE_IDS)], Annotated[int, Field(ge=1, le=999)]] = Field(  # type: ignore[valid-type]
        default_factory=dict, max_length=60
    )
    next_difficulty: Literal["easy", "medium", "hard"] | None = None
    reasons: list[Annotated[str, Field(max_length=240)]] = Field(default_factory=list, max_length=6)


Bend = Annotated[float, Field(ge=0.0, le=1.0)]


class HandReference(BaseModel):
    """The patient's healthy hand, recorded per hand pose: finger bend thumb to pinky, 0 straight .. 1 curled."""
    healthy_hand: Literal["left", "right"]
    poses: dict[Literal[tuple(GESTURE_IDS)], Annotated[list[Bend], Field(min_length=5, max_length=5)]] = Field(  # type: ignore[valid-type]
        default_factory=dict, max_length=len(GESTURE_IDS)
    )


class SessionStart(BaseModel):
    affected_hand: Literal["left", "right"] = "right"
    exercises: list[Annotated[str, Field(max_length=40)]] = Field(default_factory=lambda: list(GESTURE_IDS), max_length=60)
    difficulty: Literal["easy", "medium", "hard"] = "medium"
    duration_minutes: int = Field(5, ge=1, le=120)

class SessionUpdate(BaseModel):
    score: int = Field(0, ge=0, le=100_000)
    gesture: str = Field("", max_length=40)
    match_pct: float = Field(0.0, ge=0.0, le=1.0)
    confidence: float = Field(0.0, ge=0.0, le=1.0)
    frustration: float = Field(default=0.0, ge=0.0, le=1.0)


class RehabRecommendRequest(BaseModel):
    stroke_type: str = "Normal"
    brain_region: str = "unknown"
    affected_side: str = "right"
    current_difficulty: str = "easy"
    session_num: int = 1
    scan_confidence: float = 0.8
    lesion_coverage_pct: float = 0.0
    zones_affected: int = 0
    avg_severity: float = 0.0
    avg_match_pct: float = 0.3
    avg_frustration: float = Field(default=0.0, ge=0.0, le=1.0)
    session_score: int = 0
    scan_id: str = ""
    # match (0-1) of the most recent sessions, oldest first, ending with the one just finished: the trend rule
    recent_match_pcts: list[Annotated[float, Field(ge=0.0, le=1.0)]] = Field(default_factory=list, max_length=10)


class RehabLogEntry(BaseModel):
    session_num: int = 1
    stroke_type: str = "Normal"
    brain_region: str = "unknown"
    affected_side: str = "right"
    scan_confidence: float = 0.8
    lesion_coverage_pct: float = 0.0
    zones_affected: int = 0
    avg_severity: float = 0.0
    current_difficulty: str = "easy"
    avg_match_pct: float = 0.0
    session_score: int = 0
    plan_id: str = ""
    next_difficulty: str = ""
    avg_frustration: float = 0.0


# -- Accounts (plan task 29) -------------------------------------------------

LOGIN_LIMIT = RateLimiter(limit=8, window_seconds=600)      # per client + email: slows password guessing
LOGIN_IP_LIMIT = RateLimiter(limit=40, window_seconds=600)  # per client: slows spraying many emails


class LoginRequest(BaseModel):
    email: str = Field(max_length=254)
    password: str = Field(max_length=auth.MAX_PASSWORD)


class PasswordChange(BaseModel):
    current_password: str = Field(max_length=auth.MAX_PASSWORD)
    new_password: str = Field(max_length=auth.MAX_PASSWORD)


class NewStaff(BaseModel):
    email: str = Field(max_length=254)
    password: str = Field(max_length=auth.MAX_PASSWORD)
    display_name: str = Field("", max_length=120)
    role: Literal["therapist", "admin"] = "therapist"


class NewPatient(BaseModel):
    patient_id: str = Field(pattern=r"^[A-Za-z0-9_-]{1,64}$")
    name: str = Field("", max_length=200)
    age: int = Field(0, ge=0, le=130)
    affected_side: str = Field("right", max_length=20)
    condition: str = Field("", max_length=500)
    notes: str = Field("", max_length=5000)
    therapist_id: str | None = Field(None, max_length=64)   # admins only; therapists always get the patient
    login_email: str | None = Field(None, max_length=254)  # optional: also give the patient their own login
    login_password: str | None = Field(None, max_length=auth.MAX_PASSWORD)


class TherapistAssignment(BaseModel):
    therapist_id: str | None = Field(None, max_length=64)


def _set_session_cookie(response: Response, token: str) -> None:
    response.set_cookie(
        auth.COOKIE_NAME, token, max_age=auth.SESSION_HOURS * 3600, httponly=True, samesite="strict",
        secure=COOKIE_SECURE, path="/",
    )


@app.post("/api/auth/login")
def login(req: LoginRequest, request: Request, response: Response):
    LOGIN_IP_LIMIT.check(_client(request))
    LOGIN_LIMIT.check(f"{_client(request)}|{auth.normalise_email(req.email)}")
    result = auth.login(store, req.email, req.password)
    if result is None:
        raise HTTPException(401, "Invalid email or password.")
    user, token, _expires = result
    _set_session_cookie(response, token)
    return {"user": user.public()}


@app.post("/api/auth/guest")
def guest_login(response: Response):
    """Start a restricted, password-free demo session for presentations."""
    if not ALLOW_GUEST_LOGIN:
        raise HTTPException(403, "Guest access is disabled on this server.")
    _set_session_cookie(response, GUEST_TOKEN)
    return {"user": GUEST_USER.public()}


SIGNUP_LIMIT = RateLimiter(limit=10, window_seconds=600)  # per client: slows scripted account creation
ALLOW_SIGNUP = settings.get("ALLOW_SIGNUP", "1") != "0"


class SignupRequest(BaseModel):
    email: str = Field(max_length=254)
    password: str = Field(max_length=auth.MAX_PASSWORD)
    display_name: str = Field("", max_length=120)
    # Self sign-up can create patients and therapists only; admins still come from scripts/create_admin.py.
    role: Literal["patient", "therapist"] = "patient"


@app.post("/api/auth/signup", status_code=201)
def signup(req: SignupRequest, request: Request, response: Response):
    """
    Create an account and log in. A patient gets their own patient record (no therapist yet; an admin can assign
    one). A therapist starts with no patients and adds them from the patient menu.
    """
    if not ALLOW_SIGNUP:
        raise HTTPException(403, "Sign-up is disabled on this server. Ask your clinic for an account.")
    SIGNUP_LIMIT.check(_client(request))
    email = auth.normalise_email(req.email)
    if store.get_user_by_email(email):
        raise HTTPException(409, "An account with this email already exists. Log in instead.")
    problem = auth.password_problem(req.password, email)
    if "@" not in email or problem:
        raise HTTPException(400, problem or "Enter a valid email address.")
    patient_id = None
    if req.role == "patient":
        patient_id = f"p-{storage.new_id()[:12]}"
        store.save_patient(patient_id, {"name": req.display_name.strip()[:200]})
    try:
        auth.create_account(store, email, req.password, req.role, req.display_name, patient_id)
    except storage.AccountExists:
        raise HTTPException(409, "An account with this email already exists. Log in instead.")
    except ValueError as e:
        raise HTTPException(400, str(e))
    result = auth.login(store, email, req.password)
    if result is None:  # should not happen; the account was just created
        raise HTTPException(500, "Account created, but logging in failed. Try logging in.")
    user, token, _expires = result
    _set_session_cookie(response, token)
    return {"user": user.public()}


@app.post("/api/auth/logout")
def logout(request: Request, response: Response):
    auth.logout(store, request.cookies.get(auth.COOKIE_NAME))
    response.delete_cookie(auth.COOKIE_NAME, path="/", httponly=True, samesite="strict", secure=COOKIE_SECURE)
    return {"ok": True}


@app.get("/api/auth/me")
def me(user: auth.User = Depends(current_user)):
    return {"user": user.public(), "auth_mode": AUTH_MODE}


@app.post("/api/auth/change-password")
def change_password(body: PasswordChange, request: Request, response: Response, user: auth.User = Depends(current_user)):
    if AUTH_MODE == "off":
        raise HTTPException(400, "Login is disabled on this server.")
    LOGIN_LIMIT.check(f"{_client(request)}|{user.email}")
    rec = store.get_user_by_email(user.email)
    if not rec or not auth.verify_password(body.current_password, rec["password_hash"]):
        raise HTTPException(400, "The current password is wrong.")
    problem = auth.password_problem(body.new_password, user.email)
    if problem:
        raise HTTPException(400, problem)
    auth.change_password(store, user, body.new_password)
    response.delete_cookie(auth.COOKIE_NAME, path="/", httponly=True, samesite="strict", secure=COOKIE_SECURE)
    return {"ok": True, "relogin": True}


@app.get("/api/admin/users")
def list_users(_admin: auth.User = Depends(require_role("admin"))):
    return store.list_users()


@app.post("/api/admin/users", status_code=201)
def create_staff(body: NewStaff, _admin: auth.User = Depends(require_role("admin"))):
    try:
        return auth.create_account(store, body.email, body.password, body.role, body.display_name)
    except storage.AccountExists:
        raise HTTPException(409, "An account with this email already exists.")
    except ValueError as e:
        raise HTTPException(400, str(e))


@app.get("/api/patients")
def list_patients(user: auth.User = Depends(require_role("admin", "therapist"))):
    return store.list_patients_for(None if user.role == "admin" else user.id)


@app.post("/api/patients", status_code=201)
def create_patient(body: NewPatient, user: auth.User = Depends(require_role("admin", "therapist"))):
    pid = body.patient_id
    if store.patient_exists(pid):
        raise HTTPException(409, "A patient with this id already exists.")
    therapist_id = user.id if user.role == "therapist" else body.therapist_id
    if therapist_id and user.role == "admin" and not any(
        u["id"] == therapist_id and u["role"] == "therapist" for u in store.list_users()
    ):
        raise HTTPException(400, "therapist_id is not a therapist account.")
    if bool(body.login_email) != bool(body.login_password):
        raise HTTPException(400, "Give both login_email and login_password, or neither.")
    if body.login_email:  # check before creating anything, so a bad login leaves no half-made patient behind
        email = auth.normalise_email(body.login_email)
        problem = auth.password_problem(body.login_password or "", email)
        if "@" not in email:
            raise HTTPException(400, "Enter a valid email address.")
        if problem:
            raise HTTPException(400, problem)
        if store.get_user_by_email(email):
            raise HTTPException(409, "An account with this email already exists.")

    profile = store.save_patient(pid, body.model_dump(include={"name", "age", "affected_side", "condition", "notes"}))
    store.set_patient_therapist(pid, therapist_id)
    auth.forget_access()
    login_account = None
    if body.login_email:
        try:
            login_account = auth.create_account(store, body.login_email, body.login_password or "", "patient", body.name, pid)
        except storage.AccountExists:
            raise HTTPException(409, "An account with this email already exists.")
    return {"patient": {"id": pid, "therapist_id": therapist_id, **profile}, "login": login_account}


@app.post("/api/patients/{pid}/therapist")
def assign_therapist(pid: str, body: TherapistAssignment, _admin: auth.User = Depends(require_role("admin"))):
    try:
        storage.validate_id(pid, "patient id")
    except ValueError as e:
        raise HTTPException(400, str(e))
    if body.therapist_id and not any(u["id"] == body.therapist_id and u["role"] == "therapist" for u in store.list_users()):
        raise HTTPException(400, "therapist_id is not a therapist account.")
    store.set_patient_therapist(pid, body.therapist_id)
    auth.forget_access()
    return {"id": pid, "therapist_id": body.therapist_id}


# -- Scan Endpoints ----------------------------------------------------------

def _save_upload(file: UploadFile, path: Path, limit: int = MAX_UPLOAD_BYTES) -> None:
    written = 0
    try:
        with open(path, "wb") as out:
            while chunk := file.file.read(1024 * 1024):
                written += len(chunk)
                if written > limit:
                    raise HTTPException(413, f"File too large (limit {limit // (1024 * 1024)} MB)")
                out.write(chunk)
    except BaseException:
        path.unlink(missing_ok=True)
        raise


@app.post("/api/scan/upload")
def upload_scan(request: Request, file: UploadFile = File(...), patient_id: str = Depends(consented_patient)):
    UPLOAD_LIMIT.check(_client(request))
    scan_id = storage.new_id()
    ext = Path(file.filename or "").suffix.lower()
    if ext not in IMAGE_EXTS:
        ext = ".jpg"  # never trust a user-supplied extension: ".json" would collide with the scan record
    save_path = SCANS_DIR / f"{scan_id}{ext}"
    _save_upload(file, save_path, MAX_UPLOAD_BYTES)

    result = _classify_scan(str(save_path))
    scan_record = {
        "scan_id": scan_id,
        "filename": file.filename,
        "path": save_path.relative_to(BASE_DIR).as_posix(),
        "uploaded_at": datetime.now().isoformat(),
        **result,
    }
    try:
        store.save_scan(patient_id, scan_record)
    except Exception:
        save_path.unlink(missing_ok=True)  # no orphan image when the record could not be stored
        raise
    return scan_record


@app.get("/api/scans")
def list_scans(patient_id: str = Depends(current_patient)):
    return store.list_scans(patient_id)


# Declared BEFORE /api/scan/{scan_id}: otherwise "latest-analysis" is read as a scan id and always returns 404.
@app.get("/api/scan/latest-analysis")
def latest_scan_analysis(patient_id: str = Depends(current_patient)):
    """Return the most recent scan with full stroke zone analysis."""
    latest = store.latest_scan(patient_id)
    if latest is None:
        return {"has_scan": False}
    if "stroke_analysis" not in latest and latest.get("predicted_class"):
        latest["stroke_analysis"] = _build_stroke_analysis(latest["predicted_class"], latest.get("confidence", 0))
    return {"has_scan": True, **latest}


@app.get("/api/scan/{scan_id}")
def get_scan(scan_id: str, patient_id: str = Depends(current_patient)):
    scan = store.get_scan(scan_id, patient_id)
    if scan is None:
        raise HTTPException(404, "Scan not found")
    return scan


@app.get("/api/clinic/overview")
def clinic_overview(user: auth.User = Depends(require_role("admin", "therapist"))):
    """One row per patient with explicit alerts (clinic.py). Therapists see their own patients, admins everyone."""
    patients = store.list_patients_for(None if user.role == "admin" else user.id)
    data = store.overview([p["id"] for p in patients])
    names = {u["id"]: u.get("display_name") or u["email"] for u in store.list_users() if u["role"] == "therapist"}         if user.role == "admin" else {user.id: user.display_name or user.email}
    overview = clinic.build_overview(patients, data, therapist_names=names)
    moves = store.next_moves_for([p["id"] for p in overview["patients"]])
    for row in overview["patients"]:
        row["next_moves"] = moves.get(row["id"])
    return overview


# -- RAG assistant (plan tasks 22 and 25; docs/RAG_DESIGN.md) ----------------
ASSISTANT_LIMIT = RateLimiter(limit=20, window_seconds=600)  # per account: each answer costs an API call


class HistoryTurn(BaseModel):
    q: str = Field(max_length=2000)
    a: str = Field("", max_length=4000)


class AssistantQuestion(BaseModel):
    question: str = Field(min_length=1, max_length=assistant.MAX_QUESTION)
    lang: str = Field("en", max_length=10)
    history: list[HistoryTurn] = Field(default_factory=list, max_length=10)


@app.post("/api/assistant/ask")
def assistant_ask(body: AssistantQuestion, user: auth.User = Depends(current_user),
                  patient_id: str = Depends(consented_patient)):
    """Answer from the knowledge base with citations; see assistant.py for the safety rules."""
    ASSISTANT_LIMIT.check(user.id)
    try:
        brief = assistant.patient_brief(store, patient_id)
    except storage.StoreUnavailable:
        brief = None  # still answer general questions while the database is down
    try:
        reply = assistant.answer(body.question, brief, body.lang, [t.model_dump() for t in body.history])
    except assistant.AssistantUnavailable as e:
        raise HTTPException(503, str(e))
    return reply.to_dict()


@app.get("/api/assistant/status")
def assistant_status(_user: auth.User = Depends(current_user)):
    ready = assistant._index is not None
    return {"configured": bool(settings.get("OPENAI_API_KEY")), "index_ready": ready,
            "model": settings.get("OPENAI_MODEL") or assistant.DEFAULT_MODEL,
            **({"index": assistant._index.stats()} if ready else {})}


HEATMAP_LIMIT = RateLimiter(limit=60, window_seconds=60)  # each one is a forward and backward pass on the CPU


@app.get("/api/scan/{scan_id}/heatmap")
def scan_heatmap(scan_id: str, request: Request, patient_id: str = Depends(current_patient)):
    """
    Grad-CAM overlay (PNG) showing which parts of the slice raised the score for the predicted stroke type.
    Only for stroke results: a "Normal" map would only show where the model found no evidence, which misleads.
    """
    HEATMAP_LIMIT.check(_client(request))
    scan = store.get_scan(scan_id, patient_id)
    if scan is None:
        raise HTTPException(404, "Scan not found")
    label = str(scan.get("predicted_class") or "")
    if label not in ("Hemorrhagic Stroke", "Ischemic Stroke"):
        raise HTTPException(404, "Heatmaps are only made for stroke results.")
    image_path = _scan_image_path(scan)
    if image_path is None:
        raise HTTPException(404, "The scan image is no longer stored.")
    _load_scan_model()
    if _scan_model is None:
        raise HTTPException(503, "The scan model is not loaded, so no heatmap can be made.")

    import io

    from ml import gradcam

    if not gradcam.supports(_scan_model):
        raise HTTPException(503, "This scan model does not support heatmaps.")
    try:
        image, _cam = gradcam.explain(str(image_path), _scan_model, _scan_metadata, label)
    except ValueError:
        raise HTTPException(404, "This scan's label does not match the loaded model.")
    buf = io.BytesIO()
    image.save(buf, format="PNG", optimize=True)
    return Response(buf.getvalue(), media_type="image/png")


# -- Session Endpoints -------------------------------------------------------

@app.post("/api/session/start")
def start_session(config: SessionStart, patient_id: str = Depends(consented_patient)):
    return store.create_session(patient_id, config.model_dump(), len(config.exercises) * 3)


@app.get("/api/session/{session_id}")
def get_session(session_id: str, patient_id: str = Depends(current_patient)):
    session = store.get_session(session_id, patient_id)
    if session is None:
        raise HTTPException(404, "Session not found")
    return session


@app.post("/api/session/{session_id}/update")
def update_session(session_id: str, update: SessionUpdate, patient_id: str = Depends(consented_patient)):
    found = store.add_event(session_id, patient_id, {
        "score": update.score, "gesture": update.gesture, "match_pct": update.match_pct,
        "confidence": update.confidence, "frustration": update.frustration,
    })
    if not found:
        raise HTTPException(404, "Session not found")
    return {"status": "updated"}


@app.post("/api/session/{session_id}/end")
def end_session(session_id: str, patient_id: str = Depends(consented_patient)):
    session = store.end_session(session_id, patient_id)
    if session is None:
        raise HTTPException(404, "Session not found")
    return session


@app.get("/api/sessions")
def list_sessions(patient_id: str = Depends(current_patient)):
    return [_dashboard_view(s) for s in store.list_sessions(patient_id)]


# -- Patient Profile ---------------------------------------------------------

@app.get("/api/hand/reference")
def get_hand_reference(patient_id: str = Depends(current_patient)):
    """This patient's healthy-hand reference, or null when none was recorded."""
    return {"hand_reference": store.get_hand_reference(patient_id)}


@app.put("/api/hand/reference")
def put_hand_reference(body: HandReference, patient_id: str = Depends(consented_patient)):
    """Replace the reference (all poses at once, as recorded in one sitting); no poses clears it."""
    return {"hand_reference": store.save_hand_reference(patient_id, body.model_dump())}


@app.get("/api/patient")
def get_patient(patient_id: str = Depends(current_patient)):
    return store.get_patient(patient_id)


@app.post("/api/patient")
def update_patient(profile: PatientProfile, patient_id: str = Depends(current_patient)):
    return store.save_patient(patient_id, profile.model_dump())


@app.get("/api/patient/next-moves")
def get_next_moves(patient_id: str = Depends(current_patient)):
    """Moves suggested for this patient's next session (the fingers that lagged in the last one), or null."""
    return {"next_moves": store.get_next_moves(patient_id)}


@app.put("/api/patient/next-moves")
def put_next_moves(body: NextMoves, patient_id: str = Depends(consented_patient)):
    """Replace the suggestions after a session; an empty list clears them."""
    return {"next_moves": store.save_next_moves(patient_id, [s.model_dump() for s in body.suggestions])}


@app.get("/api/patient/progress-state")
def get_progress_state(patient_id: str = Depends(current_patient)):
    """What carries into this patient's next session (eased poses, next difficulty and why), or null."""
    return {"progress_state": store.get_progress_state(patient_id)}


@app.put("/api/patient/progress-state")
def put_progress_state(body: ProgressState, patient_id: str = Depends(consented_patient)):
    """Replace the carry-over after a session; nothing eased and no difficulty clears it."""
    return {"progress_state": store.save_progress_state(patient_id, body.model_dump())}


# -- Consent, data export and deletion, audit trail ----------------------------------------------------

class ConsentDecision(BaseModel):
    version: str = Field(max_length=40)
    accept: bool


@app.get("/api/patient/consent")
def get_consent(patient_id: str = Depends(current_patient)):
    record = store.get_consent(patient_id)
    return {"text": consent.text(), "consent": record, "current": consent.is_current(record), "required": REQUIRE_CONSENT}


@app.post("/api/patient/consent")
def post_consent(body: ConsentDecision, user: auth.User = Depends(current_user),
                 patient_id: str = Depends(current_patient)):
    """
    Accept the version shown (it must be the one in force), or withdraw. A therapist or admin may record consent the
    patient gave in clinic; the record says so.
    """
    if not body.accept:
        store.save_consent(patient_id, None)
        return {"consent": None, "current": False}
    if body.version != consent.CONSENT_VERSION:
        raise HTTPException(409, "The consent text has changed. Please read the new version.")
    record = {
        "version": consent.CONSENT_VERSION,
        "accepted_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "recorded_by": user.id,
        "recorder_role": user.role,
        "method": "self" if user.role == "patient" else "recorded_by_staff",
    }
    return {"consent": store.save_consent(patient_id, record), "current": True}


@app.get("/api/patient/export")
def export_patient(patient_id: str = Depends(current_patient)):
    """Everything stored about this patient, as a downloadable JSON file (scan images are listed, not embedded)."""
    body = json.dumps(store.export_patient(patient_id), indent=2, default=str)
    return Response(body, media_type="application/json", headers={
        "Content-Disposition": f'attachment; filename="neurosense-{patient_id}-data.json"',
    })


DELETE_CONFIRMATION = "DELETE MY DATA"


class DeletionRequest(BaseModel):
    confirm: str = Field(max_length=40)


@app.post("/api/patient/delete")
def delete_patient(body: DeletionRequest, response: Response, request: Request,
                   user: auth.User = Depends(current_user), patient_id: str = Depends(current_patient)):
    """
    Delete everything stored about this patient, and the scan images on disk. Cannot be undone; the typed confirmation
    guards against a stray click. The audit trail keeps a record that it happened (no health data in it).
    """
    if body.confirm.strip().upper() != DELETE_CONFIRMATION:
        raise HTTPException(400, f'Type "{DELETE_CONFIRMATION}" to confirm.')
    out = store.delete_patient_data(patient_id)
    removed_files = 0
    for rel in out.pop("image_paths", []):
        path = (BASE_DIR / rel).resolve()
        try:
            path.relative_to(SCANS_DIR.resolve())  # only ever delete inside the scans folder
        except ValueError:
            continue
        if path.is_file():
            path.unlink(missing_ok=True)
            removed_files += 1
    out["image_files"] = removed_files
    auth.forget_access()
    auth.cache.clear()
    if user.role == "patient" and user.patient_id == patient_id:
        # the patient's own login went with the data
        response.delete_cookie(auth.COOKIE_NAME, path="/", httponly=True, samesite="strict", secure=COOKIE_SECURE)
    request.state.audit_detail = {k: v for k, v in out.items()}
    return {"deleted": out}


@app.get("/api/patient/access-log")
def access_log(patient_id: str = Depends(current_patient), limit: int = Query(default=100, ge=1, le=1000)):
    """Who changed or read this patient's records, and when (roles, not names: staff ids stay internal)."""
    rows = store.list_audit(patient_id, limit)
    return {"entries": [{k: r.get(k) for k in ("at", "actor_role", "action", "status")} for r in rows]}


@app.get("/api/admin/audit")
def admin_audit(_admin: auth.User = Depends(require_role("admin")), patient_id: str | None = Query(default=None, max_length=64),
                limit: int = Query(default=200, ge=1, le=5000)):
    return {"entries": store.list_audit(patient_id, limit)}


# -- Rehab Recommender Endpoints ----------------------------------------------

@app.post("/api/rehab/recommend")
def rehab_recommend(req: RehabRecommendRequest, _user: auth.User = Depends(current_user)):
    """AI-driven exercise plan + difficulty for the next rehab session."""
    from rehab_recommender import get_recommender

    recommender = get_recommender()
    result = recommender.recommend(req.model_dump())
    return result


@app.post("/api/rehab/log")
def rehab_log(entry: RehabLogEntry, patient_id: str = Depends(consented_patient)):
    """
    Store a completed session as a training row for the rehab model, so train_rehab_model.py can retrain on
    real sessions instead of only the synthetic bootstrap set.
    """
    store.add_rehab_log(patient_id, entry.model_dump())
    return {"ok": True, "storage": store.kind}


@app.get("/api/rehab/progress")
def rehab_progress(patient_id: str = Depends(current_patient)):
    """Neuroplasticity progress summary: match % trend across this patient's completed sessions."""
    points = [
        {
            "session_id": s["session_id"],
            "started_at": s["started_at"],
            "avg_match_pct": round(s["avg_match"] * 100, 1),
            "avg_frustration": round(s["avg_frustration"], 3),
            "score": s["score"],
            "exercises_completed": s["exercises_completed"],
            "difficulty": s["difficulty"],
        }
        for s in store.session_summaries(patient_id)
    ]

    streak = 0
    for p in reversed(points):
        if p["avg_match_pct"] > 0:
            streak += 1
        else:
            break

    return {
        "total_sessions": len(points),
        "streak_sessions": streak,
        # a change of under 3 points over the last five sessions counts as stable (clinic.trend)
        "trend": clinic.trend([p["avg_match_pct"] for p in points]),
        "history": points,
    }


# -- Therapist report --------------------------------------------------------

def _scan_image_path(scan: dict[str, Any] | None) -> Path | None:
    """The stored image for a scan, only if it really lives inside the scans folder."""
    rel = (scan or {}).get("path")
    if not isinstance(rel, str) or not rel:
        return None
    try:
        path = (BASE_DIR / rel).resolve()
        path.relative_to(SCANS_DIR.resolve())
    except (ValueError, OSError):
        return None
    return path if path.is_file() else None


@app.get("/api/report/pdf")
def download_report(patient_id: str = Depends(current_patient)):
    """A PDF progress report for this patient: profile, latest scan, current plan, progress chart and sessions."""
    import report_pdf
    from rehab_recommender import PLAN_POOLS

    scan = store.latest_scan(patient_id)
    logs = store.export_rehab_logs(patient_id)
    plan = None
    for row in reversed(logs):  # the most recent log that actually names a plan
        if row.get("plan_id"):
            plan = {
                "plan_label": PLAN_POOLS.get(row["plan_id"], {}).get("label", row["plan_id"]),
                "next_difficulty": row.get("next_difficulty") or "",
                "logged_at": row.get("logged_at"),
            }
            break
    now = datetime.now(timezone.utc)
    pdf = report_pdf.build_report({
        "patient_id": patient_id,
        "profile": store.get_patient(patient_id),
        "scan": scan,
        "scan_image": _scan_image_path(scan),
        "summaries": store.session_summaries(patient_id),
        "last_plan": plan,
        "generated_at": now,
    })
    return Response(
        content=pdf,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="rehab-report-{patient_id}-{now:%Y%m%d}.pdf"',
            "Cache-Control": "no-store",  # health data: never cache
        },
    )


# -- Voice Endpoints ---------------------------------------------------------

@app.post("/api/voice/generate")
def generate_voices(_admin: auth.User = Depends(require_role("admin"))):
    """Bulk-generates every cached phrase (costs ElevenLabs credits), so it is an operator action, off by default."""
    if settings.get("ALLOW_VOICE_GENERATE") != "1":
        raise HTTPException(403, "Disabled. Set ALLOW_VOICE_GENERATE=1 on the server to allow bulk generation.")
    from voice_feedback import VoiceFeedback
    vf = VoiceFeedback()
    results = vf.generate_all()
    return {
        "generated": sum(v for v in results.values()),
        "total": len(results),
        "details": results,
    }


@app.get("/api/voice/status")
async def voice_status():
    from voice_feedback import VoiceFeedback
    vf = VoiceFeedback()
    status = vf.cache_status()
    return {
        "cached": sum(v for v in status.values()),
        "total": len(status),
        "phrases": status,
    }


class TTSRequest(BaseModel):
    text: str = Field(min_length=1, max_length=300)
    lang: str = Field(default="en", pattern=r"^[a-z]{2,3}(-[A-Za-z]{2,4})?$")


@app.get("/api/voice/tts/available")
async def tts_available():
    from voice_feedback import _load_api_key
    return {"elevenlabs": bool(_load_api_key())}


@app.post("/api/voice/tts")
def tts(req: TTSRequest, request: Request, _user: auth.User = Depends(current_user)):
    """
    Speak a phrase via ElevenLabs Eleven v3, told which language it is (so Indian languages get the right accent
    instead of being guessed from the script). Cached on disk by content hash, so each phrase is paid for once.
    """
    import hashlib
    import urllib.error
    import urllib.request

    from voice_feedback import VoiceFeedback, _load_api_key

    api_key = _load_api_key()
    if not api_key:
        raise HTTPException(503, "ELEVENLABS_API_KEY not configured")

    digest = hashlib.sha1(
        f"{VoiceFeedback.VOICE_ID}|{VoiceFeedback.MODEL_ID}|{req.lang}|{req.text}".encode("utf-8")
    ).hexdigest()[:20]
    path = VOICE_DIR / "tts" / f"{digest}.mp3"
    if not path.exists():
        TTS_LIMIT.check(_client(request))  # cached phrases are free, so only new synthesis counts
        path.parent.mkdir(parents=True, exist_ok=True)
        body = json.dumps({"text": req.text, "model_id": VoiceFeedback.MODEL_ID,
                           "language_code": req.lang.split("-")[0].lower()}).encode("utf-8")
        request = urllib.request.Request(
            f"https://api.elevenlabs.io/v1/text-to-speech/{VoiceFeedback.VOICE_ID}?output_format=mp3_44100_128",
            data=body,
            headers={"xi-api-key": api_key, "Content-Type": "application/json", "Accept": "audio/mpeg"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=20) as resp:
                path.write_bytes(resp.read())
        except (urllib.error.URLError, TimeoutError) as e:
            print(f"[server] ElevenLabs request failed: {e}")
            raise HTTPException(502, "Voice service unavailable")
    return FileResponse(str(path), media_type="audio/mpeg")


@app.get("/api/voice/play/{key}")
async def play_voice(key: str):
    # The key becomes a file name: on Windows "..\\" would otherwise climb out of the voice folder.
    if not storage.ID_RE.match(key):
        raise HTTPException(404, "Voice file not found")
    path = VOICE_DIR / f"{key}.mp3"
    if not path.exists():
        raise HTTPException(404, "Voice file not found")
    return FileResponse(str(path), media_type="audio/mpeg")


# -- WebSocket for real-time session updates ---------------------------------

_ws_connections: dict[str, list[WebSocket]] = {}


def _origin_allowed(origin: str | None, host: str | None) -> bool:
    """No Origin (not a browser) or same origin or an allowed origin. CORS does not cover WebSockets."""
    if not origin:
        return True
    from urllib.parse import urlsplit

    if host and urlsplit(origin).netloc == host:
        return True
    return origin in ALLOWED_ORIGINS


@app.websocket("/ws/session/{session_id}")
async def session_websocket(
    websocket: WebSocket, session_id: str, patient_id: str = Query(default=storage.DEFAULT_PATIENT)
):
    # Browsers cannot set headers on a WebSocket, so the patient id is a query parameter here.
    if not _origin_allowed(websocket.headers.get("origin"), websocket.headers.get("host")):
        await websocket.close(code=1008)
        return
    try:
        token = websocket.cookies.get(auth.COOKIE_NAME)
        if AUTH_MODE == "off":
            user = DEV_USER
        elif ALLOW_GUEST_LOGIN and token and secrets.compare_digest(token, GUEST_TOKEN):
            user = GUEST_USER
        else:
            user = await run_in_threadpool(auth.resolve, store, token)
        if user is None:
            raise auth.Forbidden("not logged in")
        patient_id = await run_in_threadpool(auth.resolve_patient, store, user, patient_id)
        session = await run_in_threadpool(store.get_session, session_id, patient_id)
    except (ValueError, auth.Forbidden, storage.StoreUnavailable):
        session = None
    if session is None:  # unknown, or another patient's session
        await websocket.close(code=1008)
        return
    await websocket.accept()

    _ws_connections.setdefault(session_id, []).append(websocket)

    try:
        while True:
            data = await websocket.receive_json()
            if not isinstance(data, dict):
                continue

            try:
                await run_in_threadpool(store.add_event, session_id, patient_id, data)
            except storage.StoreUnavailable:
                pass  # keep relaying live updates even if saving them failed

            for ws in _ws_connections.get(session_id, []):
                if ws != websocket:
                    try:
                        await ws.send_json(data)
                    except Exception:
                        pass
    except Exception:
        pass
    finally:
        if session_id in _ws_connections:
            _ws_connections[session_id] = [
                ws for ws in _ws_connections[session_id] if ws != websocket
            ]


# -- Browser error reports ---------------------------------------------------

CLIENT_ERROR_LIMIT = RateLimiter(limit=20, window_seconds=600)


class ClientError(BaseModel):
    kind: Literal["error", "unhandledrejection", "react"]
    message: str = Field(max_length=500)
    stack: str = Field(default="", max_length=4000)
    # the page's path only: the website strips the query string, and no route here holds a patient id
    path: str = Field(default="", max_length=200, pattern=r"^(/[A-Za-z0-9/_-]*)?$")
    version: str = Field(default="", max_length=40)


@app.post("/api/client-error", status_code=204)
def client_error(body: ClientError, request: Request):
    """
    A browser error, written to the server log next to the request logs. No login needed (the login page can fail
    too), so it is rate-limited per client and stores nothing.
    """
    CLIENT_ERROR_LIMIT.check(_client(request))
    observability.log("client_error", rid=request.state.request_id, kind=body.kind, path=body.path,
                      message=body.message, stack=body.stack[:1500], version=body.version)
    return Response(status_code=204)


# -- Health check ------------------------------------------------------------

@app.get("/api/health")
def health():
    _load_scan_model()
    out: dict[str, Any] = {
        "status": "ok",
        "version": settings.get("APP_VERSION") or "dev",
        "scan_model": _scan_model is not None,
        "storage": store.kind,
    }
    try:
        store.ping()
        counts = store.stats()
        out.update(storage_ok=True, sessions_count=counts["sessions"], counts=counts)
    except storage.StoreUnavailable:
        out.update(status="degraded", storage_ok=False)
    return out


# -- Main --------------------------------------------------------------------

if __name__ == "__main__":
    print("=" * 60)
    print("  REHAB AI — Backend Server")
    print("  http://localhost:8000")
    print("  Docs: http://localhost:8000/docs")
    print("=" * 60)
    uvicorn.run("server:app", host="0.0.0.0", port=8000, reload=True)
