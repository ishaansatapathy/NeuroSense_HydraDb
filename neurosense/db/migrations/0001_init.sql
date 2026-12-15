-- Initial schema. Applied by storage.PgStore.migrate() inside one transaction, with search_path already set.
-- Never edit an applied migration: add 0002_*.sql instead.

CREATE TABLE patients (
    id            text PRIMARY KEY CHECK (id ~ '^[A-Za-z0-9_-]{1,64}$'),
    name          text NOT NULL DEFAULT '',
    age           integer NOT NULL DEFAULT 0 CHECK (age BETWEEN 0 AND 130),
    affected_side text NOT NULL DEFAULT 'right',
    condition     text NOT NULL DEFAULT '',
    therapist     text NOT NULL DEFAULT '',
    notes         text NOT NULL DEFAULT '',
    created_at    timestamptz NOT NULL DEFAULT now(),
    updated_at    timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE scans (
    id              text PRIMARY KEY,
    patient_id      text NOT NULL REFERENCES patients(id) ON DELETE CASCADE,
    filename        text,
    image_path      text,
    predicted_class text,
    confidence      double precision,
    result          jsonb NOT NULL,
    uploaded_at     timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX scans_patient_uploaded ON scans (patient_id, uploaded_at DESC);

CREATE TABLE sessions (
    id                  text PRIMARY KEY,
    patient_id          text NOT NULL REFERENCES patients(id) ON DELETE CASCADE,
    status              text NOT NULL CHECK (status IN ('active', 'completed')),
    config              jsonb NOT NULL,
    score               integer NOT NULL DEFAULT 0,
    total_exercises     integer NOT NULL DEFAULT 0,
    exercises_completed integer NOT NULL DEFAULT 0,
    avg_match           double precision,
    peak_match          double precision,
    duration_seconds    integer NOT NULL DEFAULT 0,
    started_at          timestamptz NOT NULL,
    ended_at            timestamptz
);
CREATE INDEX sessions_patient_started ON sessions (patient_id, started_at DESC);

CREATE TABLE session_events (
    id          bigserial PRIMARY KEY,
    session_id  text NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
    at          timestamptz NOT NULL DEFAULT now(),
    gesture     text,
    match_pct   double precision,
    confidence  double precision,
    frustration double precision,
    score       integer,
    extra       jsonb NOT NULL DEFAULT '{}'::jsonb
);
CREATE INDEX session_events_session ON session_events (session_id, at);

CREATE TABLE rehab_logs (
    id                  bigserial PRIMARY KEY,
    patient_id          text NOT NULL REFERENCES patients(id) ON DELETE CASCADE,
    logged_at           timestamptz NOT NULL DEFAULT now(),
    session_num         integer,
    stroke_type         text,
    brain_region        text,
    affected_side       text,
    scan_confidence     double precision,
    lesion_coverage_pct double precision,
    zones_affected      integer,
    avg_severity        double precision,
    current_difficulty  text,
    avg_match_pct       double precision,
    session_score       integer,
    plan_id             text,
    next_difficulty     text,
    avg_frustration     double precision
);
CREATE INDEX rehab_logs_patient ON rehab_logs (patient_id, logged_at);
