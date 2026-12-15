-- The patient's own healthy hand, recorded pose by pose (website/src/components/ReferenceCapture.tsx):
--   {"healthy_hand": "left" | "right", "poses": {"<pose id>": [thumb, index, middle, ring, pinky]}}
-- Bend per finger is 0 (straight) to 1 (fully curled). The affected hand is then matched against this shape as well as
-- the generic pose, so the target is what this patient's body can do. Null means no reference was recorded.

ALTER TABLE patients ADD COLUMN hand_reference jsonb;
ALTER TABLE patients ADD COLUMN hand_reference_at timestamptz;
