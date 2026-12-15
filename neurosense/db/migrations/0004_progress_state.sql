-- What carries from one session to the next, so a patient never starts from zero (website/src/pages/Session.tsx):
--   pose_levels      the coach's assist level per pose (1 = easier form, 2 = easier and slower), poses at full level omitted
--   next_difficulty  the difficulty decided when the last session ended, by the same rule that the next session uses
--   reasons          why that difficulty was chosen, shown to the patient and the therapist
-- One small document per patient, replaced after every session; null means nothing carries over.

ALTER TABLE patients ADD COLUMN progress_state jsonb;
ALTER TABLE patients ADD COLUMN progress_state_at timestamptz;
