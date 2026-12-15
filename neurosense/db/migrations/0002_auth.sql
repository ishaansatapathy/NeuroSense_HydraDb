-- Accounts, login sessions, and which therapist looks after which patient.

CREATE TABLE users (
    id            text PRIMARY KEY,
    email         text NOT NULL UNIQUE CHECK (email = lower(email) AND position('@' in email) > 1),
    password_hash text NOT NULL,
    role          text NOT NULL CHECK (role IN ('admin', 'therapist', 'patient')),
    display_name  text NOT NULL DEFAULT '',
    patient_id    text REFERENCES patients(id) ON DELETE CASCADE,
    disabled      boolean NOT NULL DEFAULT false,
    created_at    timestamptz NOT NULL DEFAULT now(),
    -- a patient account is tied to exactly one patient record; staff accounts to none
    CHECK ((role = 'patient') = (patient_id IS NOT NULL))
);
CREATE UNIQUE INDEX users_one_login_per_patient ON users (patient_id) WHERE patient_id IS NOT NULL;

ALTER TABLE patients ADD COLUMN therapist_id text REFERENCES users(id) ON DELETE SET NULL;
CREATE INDEX patients_therapist ON patients (therapist_id);

-- Only a hash of the token is stored, so a database leak does not hand out live sessions.
CREATE TABLE auth_sessions (
    token_hash text PRIMARY KEY,
    user_id    text NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    created_at timestamptz NOT NULL DEFAULT now(),
    expires_at timestamptz NOT NULL
);
CREATE INDEX auth_sessions_user ON auth_sessions (user_id);
CREATE INDEX auth_sessions_expiry ON auth_sessions (expires_at);
