# RehabTwin (NeuroSense hand and scan module)

A rehabilitation exercise guide for people recovering from stroke. A head CT slice is labelled by software, the app
prescribes hand and arm exercises to match, a webcam checks the patient's pose, and repeated practice is tracked over
time (the idea behind it is neuroplasticity: regular, task-specific repetition).

> **Research prototype. Not a medical device, not a diagnosis.** Read [What it is not](#what-it-is-not) before using it.

## What works today

- Upload a head CT slice: an input gate rejects photos, documents and blank images; an EfficientNet-B0 labels the rest
  Hemorrhagic, Ischemic or Normal with a calibrated screening rule, a "needs review" flag and, for strokes, a Grad-CAM
  heatmap of where the model looked; a rule-based step estimates the brain region.
- A rehab model picks an exercise plan and a difficulty, with the reasons shown. A safety rule eases difficulty when the
  webcam estimates the patient is straining.
- Live session: hand and arm pose matching in the browser (MediaPipe), mood estimate, spoken instructions in six
  languages (English, Hindi, Spanish, French, Arabic, Chinese; ElevenLabs when a key is set, the browser voice otherwise).
- Progress dashboard and a downloadable **PDF report** for a therapist.
- **3D hand twin** in every session: a grey jointed hand that follows yours from the camera, the target pose as a
  faint ghost over it, and fingers that are off target lit amber, with live per-finger bend. A coach watches for
  movements that aren't happening: it asks for the hand when it's out of view, nudges a frozen hand, names the finger
  that's off, and after repeated misses eases the pose step by step (easier variant, partial bend counts, slower
  pace), stepping back up once the patient succeeds. Recorded scores stay the camera's own, unassisted numbers.
- **Progress carries between sessions**: poses still eased at the end of a session start eased in the next one, and
  the next difficulty is decided once, when a session ends (model, then a three-session trend rule, then the strain
  rule), shown with its reason, and used as-is when the next session starts.
- **Progression ladders**: a pose held cleanly (full level, never eased) two sessions in a row is swapped for the next
  harder pose of its family (half fist → claw → fist, wide pinch → pinch → tripod → OK sign, and so on).
- **Your healthy hand as the target**: the patient records each hand pose once with the healthy hand; the affected hand
  is then matched against that shape as well as the standard one, so the target is what this patient's body can do.
- **Arm exercises are scored from the arm**: arm raise, shoulder lift and elbow bend from MediaPipe Pose joint angles
  (partial range earns partial credit), wrist circles from how much of a circle the hand sweeps. Heuristic webcam
  angles, not goniometer readings.
- **Rehab assistant**: questions answered from licence-checked sources with citations, in six languages; refuses
  diagnosis and medication questions and sends emergencies to emergency services. 48 of 48 on its evaluation set
  ([docs/RAG_DESIGN.md](docs/RAG_DESIGN.md)).
- **Clinic overview** for therapists and admins: every patient on one page, those needing attention first, with
  rule-based alerts (scan needs review, high strain, declining match, inactive).
- **Login with three roles.** Therapists see only their own patients and can add new ones, each with their own
  patient login; a patient sees only their own record; an admin manages accounts. See [Accounts](#accounts).
- Data in PostgreSQL (Neon) or, without a database, in files.

## What it is not

- **Not clinically validated yet.** The exercise plans are the team's design notes. A doctor we discussed the
  approach with said it could be taken forward to clinical validation; that has not been done. There has been no
  clinical study or trial of the app, and no real patient data has been used.
- **The scan model is research-grade.** With its calibrated screening rule it found 97% of stroke slices in the test
  split (10 of 330 missed, 39 false alarms in 664 normals), but that split still leaks (no patient ids in the data), so
  treat it as optimistic. On the dataset's less-leaky external check it found 66 of 70 strokes. The strokes it misses it
  misses confidently, so a Normal result never rules out a stroke. Details: [docs/MODEL_CARDS.md](docs/MODEL_CARDS.md).
- **The rehab model learned from synthetic data.** Its 99% accuracy shows it learned our own rules, not that they suit
  real patients. No real patient data has been used.
- **Not ready for real patient data yet.** Login, access control, consent, data export and deletion and an audit
  trail exist, but the consent text has not been reviewed by a lawyer or ethics committee, there has been no independent
  security review, and the database is US-hosted by default. See [DATA_SOURCES.md](DATA_SOURCES.md).
- **Training data licence is not cleared for commercial use.** Same file.

## Architecture

```mermaid
flowchart LR
    subgraph Browser
        UI[React app<br/>pages, MediaPipe pose + mood,<br/>6 languages]
    end
    subgraph Server["FastAPI server"]
        GATE[CT input gate]
        CLS[Scan classifier<br/>EfficientNet-B0]
        REC[Rehab recommender<br/>+ strain safety rule]
        PDF[PDF report]
        STORE[Storage layer]
    end
    UI -- "/api, login cookie" --> AUTH[Login + roles] --> GATE --> CLS
    UI --> REC
    UI --> PDF
    GATE & CLS & REC & PDF --> STORE
    STORE -- DATABASE_URL set --> PG[(PostgreSQL / Neon)]
    STORE -- not set --> FILES[(JSON files in data/)]
    UI -. voice .-> EL[ElevenLabs]
```

In Docker, nginx serves the app and forwards `/api` to the server, so the browser only talks to one origin.

## Quick start

Needs Python 3.12 or newer and Node 22.

```bash
pip install -r requirements-train.txt          # everything, incl. training and tests
cp .env.example .env                           # then fill in what you use (see below)
python scripts/check_keys.py                   # checks each key without printing it

python scripts/create_admin.py --email you@example.com --name "Your Name"   # first account (asks for a password)
uvicorn server:app --port 8000                 # API
cd website && npm ci && npm run dev            # app on http://localhost:5173, log in there
```

The trained scan model is not in git (large files are ignored). Without it the app says so and returns clearly labelled
placeholder results. To create it:

```bash
python scripts/download_dataset.py             # needs KAGGLE_API_TOKEN
python scripts/prepare_scan_dataset.py         # clean, group, split
python train_scan_ct.py --name res384final --img-size 384 --promote   # ~26 min on a mid-range GPU; promotes only if good enough
python scripts/calibrate_scan.py --name res384final                   # fit the screening rule on validation
```

### Docker

```bash
docker compose up --build                      # app on http://localhost:8080
```

Reads `DATABASE_URL`, `ELEVENLABS_API_KEY`, `OPENAI_API_KEY`, `OPENAI_MODEL`, `AUTH_MODE` and `COOKIE_SECURE` from `.env` and mounts `./models` read-only
for the scan model. Only those keys reach the container. `docker compose --profile local-db up` adds a local PostgreSQL.
Create the first admin inside the container, so it lands in the same storage the server uses:

```bash
docker compose exec api python scripts/create_admin.py --email you@example.com
```

## Configuration (`.env`)

| Key | Needed for |
|---|---|
| `DATABASE_URL` | PostgreSQL (Neon: console > Connect). Empty means files in `data/` |
| `ELEVENLABS_API_KEY` | Spoken instructions via Eleven v3, including Hindi, Tamil, Telugu, Bengali, Marathi, Gujarati, Kannada, Malayalam, Punjabi and Urdu (browser voice otherwise) |
| `KAGGLE_API_TOKEN` | Downloading the training data |
| `OPENAI_API_KEY`, `OPENAI_MODEL` | The rehab assistant's answers (default `gpt-6-luna`; see `docs/RAG_DESIGN.md` before changing it) |
| `HF_TOKEN`, `HF_REPO_ID` | Planned model registry, not used by the app yet |
| `SCAN_MODEL_DIR` | Optional: where `brain_scan_classifier.pt` lives |
| `CORS_ORIGINS` | Only if the front end is on another origin than the API (comma-separated, no `*`) |
| `ALLOW_VOICE_GENERATE` | `1` enables bulk voice generation (off by default because it costs credits) |
| `AUTH_MODE` | `required` (default). `off` turns login off and makes everyone an admin: own machine only |
| `COOKIE_SECURE` | `1` when the site is served over HTTPS (the login cookie is then never sent unencrypted) |
| `APP_ENV` | `production` makes the API refuse to start with any demo-only setting (login off, guest button, HTTP-only cookie, consent off, bulk voice generation) |
| `ALLOW_GUEST_LOGIN` | `1` shows a password-free, patient-only demo button. Off in Docker and in `.env.example`; only for a controlled demo |
| `REQUIRE_CONSENT` | `1` (default): scans, sessions and assistant questions wait for the patient's consent. `0` for local experiments only |

`.env` is git-ignored and a test fails if any value from it, or anything shaped like a key, appears in a tracked file.

## Accounts

| Role | Can |
|---|---|
| Admin | Everything: create therapist and admin accounts (`POST /api/admin/users`), assign patients to therapists |
| Therapist | Open and add **their own** patients (navbar patient menu), optionally giving each one a login |
| Patient | Use the app for **their own** record only; the patient menu is hidden |

- Nobody can sign up through the website. The first admin comes from `scripts/create_admin.py`; everyone else is
  created by an admin or, for patients, by their therapist.
- Passwords: at least 10 characters, stored as salted scrypt hashes. Logins are rate-limited per client and email.
- The session is an HttpOnly, SameSite=Strict cookie that page scripts cannot read; it lasts 12 hours. Logging out
  ends it at once; changing the password ends every session of that account.

## Tests

```bash
python -m pytest                               # ~300 tests, ~2 minutes with a database
SKIP_DB_TESTS=1 python -m pytest               # without database tests
cd website && npx tsc -b --noEmit && npx eslint src && npm test
```

Database tests run in a throw-away schema that is dropped afterwards; real data is never touched.

## Layout

| Path | What |
|---|---|
| `server.py`, `storage.py`, `db/migrations/` | API, persistence (files or PostgreSQL), schema |
| `ml/` | CT input gate, preprocessing, scan inference, brain region rules |
| `rehab_recommender.py`, `train_rehab_model.py`, `generate_rehab_data.py` | Rehab models and their synthetic data |
| `train_scan_ct.py`, `scripts/` | Scan model training, dataset download and preparation, key check, migration |
| `report_pdf.py` | Therapist PDF |
| `knowledge/` | Licence-checked sources for the planned RAG assistant ([SOURCES.md](knowledge/SOURCES.md), design: [docs/RAG_DESIGN.md](docs/RAG_DESIGN.md)) |
| `website/` | React + Vite + TypeScript app |
| `docs/` | Data card and model cards |

`PROJECT_DOCUMENTATION.md` is the original concept write-up; its status table is out of date.

## Data and privacy

Brain scans are health data. Scans and sessions go to the database named in `DATABASE_URL` (Neon is a US-hosted cloud
service unless you pick another region); scan images stay on the server's disk. Access needs a login (see
[Accounts](#accounts)).

- **Consent first.** Before the first scan, session or assistant question the patient reads and accepts a versioned
  consent text ([consent.py](consent.py)); a therapist can record consent given in clinic, and the record says so.
  Until then the server refuses that work. A new text version asks everyone again; consent can be withdrawn.
- **Privacy & my data** (user menu): download everything stored as one JSON file, see who changed or read the record,
  and delete it all (profile, scans and their image files, sessions, saved progress, the patient's login) behind a typed
  confirmation.
- **Audit trail.** Every change, login and bulk read (PDF report, export) is recorded with who, what, when and the
  outcome, never request bodies. Entries outlive a deletion, as proof it happened. Admins read it at `/api/admin/audit`.
- **Honest labels.** The brain region shown is the typical one for the stroke type, not found on the image; zone
  severities and lesion coverage are an experimental brightness and asymmetry estimate. The app and the PDF say so.
