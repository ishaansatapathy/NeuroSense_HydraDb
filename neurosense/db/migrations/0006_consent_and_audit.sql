-- Consent and an audit trail (consent.py, server.py).
--
-- patients.consent: {"version", "accepted_at", "recorded_by", "recorder_role", "method": "self" | "recorded_by_staff"},
-- null when never given or withdrawn. Health-data endpoints refuse work until it matches consent.CONSENT_VERSION.
--
-- audit_log: one row per request that changes data or reads a patient's records in bulk (report, export), plus logins.
-- No foreign keys on purpose: entries must outlive a deleted patient or account, as proof that the deletion happened.
-- Nothing in the app updates or deletes rows here.

ALTER TABLE patients ADD COLUMN consent jsonb;

CREATE TABLE audit_log (
    id         bigserial PRIMARY KEY,
    at         timestamptz NOT NULL DEFAULT now(),
    actor_id   text,
    actor_role text,
    action     text NOT NULL,
    patient_id text,
    status     integer,
    detail     jsonb NOT NULL DEFAULT '{}'::jsonb
);
CREATE INDEX audit_log_patient ON audit_log (patient_id, at DESC);
CREATE INDEX audit_log_at ON audit_log (at DESC);
