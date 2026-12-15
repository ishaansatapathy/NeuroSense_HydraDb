---
id: "rehabtwin-exercise-plans"
title: "How RehabTwin chooses exercises"
storage: "full_text"
source_type: "first_party"
publisher: "RehabTwin project team"
year: "2026"
authors: []
doi: ""
pmcid: ""
source_url: ""
licence: "Project's own text"
licence_url: ""
licence_check: "Generated from rehab_recommender.py; not third-party material"
attribution: "RehabTwin project team design notes. Not clinical guidance."
topic: "what the app prescribes and how difficulty is adjusted"
retrieved: "2026-11-02"
---
# How RehabTwin chooses exercises

These are the project team's own design notes, describing what the software does. They are not clinical guidance and have not been reviewed by a clinician. For why task-specific, repetitive practice is used, see the cited research documents in this knowledge base.

## Steps

1. A head CT slice is checked to look like a CT image, then a model labels it Hemorrhagic, Ischemic or Normal. The label is a research-prototype result, not a diagnosis.
2. A rule-based step estimates the brain region involved from the scan.
3. A rehab model trained on synthetic sessions picks one exercise plan (below) from the stroke type, region, severity measures and past sessions.
4. A second model suggests the difficulty (easy, medium or hard) for the next session.
5. A safety rule then adjusts difficulty using the webcam mood estimate from the last session: high strain (at or above 55%) lowers difficulty by one level, and moderate strain (at or above 30%) stops difficulty from increasing.

The difficulty model was trained on synthetic sessions in which difficulty rises one level when the average pose match is above 70% (from the third session on) and falls one level when it is below 40%. Real session data is logged for retraining, but the current models have not learned from real patients.

## Exercise plans

### Hemorrhagic stroke — control & grasp (`hemorrhagic_grasp`)

Design note (unreviewed): Low-load grasps, stability, shoulder control (avoid wide extension early).

- Always included: fist, half fist
- Exercise pool: fist, half fist, tripod grasp, lateral pinch, claw, relaxed spread, flat hand, ok sign, arm raise, shoulder abduct, elbow flex
- Typical session size: about 6 exercises, more when the scan shows high severity, large lesion coverage or many affected zones.

### Ischemic stroke — fine motor & extension (`ischemic_motor`)

Design note (unreviewed): Fine pinch, pointing, wrist — typical MCA territory rehab emphasis.

- Always included: pinch, point
- Exercise pool: point, pinch, pinch wide, thumb out, open hand, number three, number two, index only, peace sign, ok sign, elbow flex, wrist circle
- Typical session size: about 6 exercises, more when the scan shows high severity, large lesion coverage or many affected zones.

### Motor region emphasis — reach & pinch (`region_motor_frontal`)

Design note (unreviewed): Frontal / motor cortical involvement — combine reach with fine motor.

- Always included: arm raise
- Exercise pool: open hand, fist, point, pinch, tripod grasp, arm raise, elbow flex, shoulder abduct, number three
- Typical session size: about 6 exercises, more when the scan shows high severity, large lesion coverage or many affected zones.

### Sensory / parietal emphasis — tactile grasps (`region_parietal_sensory`)

Design note (unreviewed): Pinch variants and tactile discrimination style tasks.

- Always included: lateral pinch
- Exercise pool: thumb out, pinch, tripod grasp, lateral pinch, pinch wide, ok sign, point, index only
- Typical session size: about 6 exercises, more when the scan shows high severity, large lesion coverage or many affected zones.

### Deep territory — compact control (`region_deep`)

Design note (unreviewed): Smaller amplitude hand movements; proximal shoulder control.

- Always included: half fist
- Exercise pool: fist, half fist, tripod grasp, claw, relaxed spread, arm raise, shoulder abduct, wrist circle
- Typical session size: about 6 exercises, more when the scan shows high severity, large lesion coverage or many affected zones.

### Visual / occipital guidance — pointing & fixation (`region_occipital`)

Design note (unreviewed): Visually guided finger targets (no heavy load).

- Always included: point
- Exercise pool: point, thumb out, peace sign, ok sign, number one, number two, number three, index only
- Typical session size: about 5 exercises, more when the scan shows high severity, large lesion coverage or many affected zones.

### No acute stroke pattern — maintenance (`normal_mobility`)

Design note (unreviewed): Light mobility & dexterity; no stroke-specific loading.

- Always included: none
- Exercise pool: peace sign, thumbs up, shaka, rock on, spread wide, open hand, number five, stop hand
- Typical session size: about 5 exercises, more when the scan shows high severity, large lesion coverage or many affected zones.

### Uncertain scan — gentle range (`uncertain_gentle`)

Design note (unreviewed): Safe, low-complexity poses until imaging is clearer.

- Always included: none
- Exercise pool: open hand, relaxed spread, fist, point, flat hand, thumb out, half fist
- Typical session size: about 5 exercises, more when the scan shows high severity, large lesion coverage or many affected zones.
