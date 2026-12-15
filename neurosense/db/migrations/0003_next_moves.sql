-- Moves suggested for a patient's next session, from the fingers that lagged in the last one (website/src/lib/moveSuggest.ts).
-- One small document per patient, replaced after every session; null means nothing is suggested.

ALTER TABLE patients ADD COLUMN next_moves jsonb;
ALTER TABLE patients ADD COLUMN next_moves_at timestamptz;
