# NeuroSense Graph: go-to-market

**One line:** a stroke survivor's reports and a 30-second webcam test become a rehab plan a physiotherapist can approve
in one minute, with the evidence path behind every exercise and the safety rules written in code.

## The problem (India)

- About **1.25 million new strokes a year and 9.4 million people living after stroke** in India (GBD 2021, as reported
  in the press). Roughly half do not regain full arm use, which puts lasting upper-limb impairment in the millions
  (our estimate).
- About **52,000 practising physiotherapists**, 0.36 per 10,000 people (World Physiotherapy), over 70% in cities.
- A home physio visit costs **Rs 800–900 in metros**; three a week is about Rs 10,000 a month, paid by the family.
  PM-JAY stroke claims centre on acute care.
- **ATTEND** (1,250 patients, 14 Indian hospitals, Lancet 2017): family-led rehab without a professional did not
  improve outcomes. So the answer is not "an app instead of a physio". It is **one physio supervising many patients at
  home**, with objective data.

## What we built in 48 hours

1. **Report → patient graph.** Each report (CT, MRI, echo, ECG, discharge, prescriptions, labs, typed or photographed)
   becomes a SelfGraph source in the patient's own HydraDB namespace, dated, with phone and ID numbers masked before
   storage. Deleting the namespace erases the patient.
2. **Safety rules in code, not in the LLM.** Blood thinners, AF/flutter, severe valve disease, sedatives and diuretics,
   low sodium, shoulder pain, spasticity, recurrent stroke: each becomes a precaution with the quote and report it came
   from. BE-FAST check before every session; any yes ends the session with an emergency screen.
3. **Webcam baseline (face + hand), in the browser.** Smile lift, mouth level, eyebrow lift, eye closure, hand
   opening, open-close speed; only numbers leave the device. A forehead that is also weak pauses face exercises and asks
   for a doctor's review (it may be a Bell's-type palsy, not stroke).
4. **Plan with paths.** Report quote or camera value → impairment → exercise → study (design, year, strength, quote,
   link), read live from HydraDB. Blocked exercises are listed with the reason.
5. **The engine is measured.** The same SelfGraph + HydraDB graph RAG is benchmarked against vector RAG on
   GraphRAG-Bench medical with a fixed dev/test split, a strict scorer and paired confidence intervals (README).
   On 1,752 held-out questions it beats standard vector RAG by **+6.3 points** (95% CI +5.0 to +7.6), +14 on
   creative questions, at +18% tokens. Our own control (dense retrieval over the same sentences) ties it: the
   accuracy gain is fact-level retrieval; the graph's own value is the path behind every answer.

## Who pays, first

| Buyer | Why they care | Offer |
|---|---|---|
| Private rehab centres and neuro departments (tier-1/2 cities) | Therapists cannot see every patient at home; discharge-to-home is where recovery stalls | Per-therapist licence: one therapist supervises 30–50 home patients |
| Families in metros | Rs 10,000/month for home visits | Plan + daily guided sessions with remote therapist review |
| Insurers / corporate health (later) | Readmissions, disability | Outcome data |

Bottom-up size (estimate, not an analyst figure): 4–5 million impaired survivors × 1% × Rs 12,000/year ≈
**Rs 50–60 crore a year**, before institutional licences.

## Competition

Indian digital physio is mostly musculoskeletal (e.g. FlexifyMe). Indian stroke players are hardware-first (Rymo
robotics, Rehabveda EEG glove). MusicGlove costs $369–569. Sword bought camera-based Kaia for $285M (Jan 2026): camera
tracking has value, and the incumbents serve US/EU payers. We found **no Indian webcam-only stroke upper-limb product
with a therapist dashboard, and no rehab product that shows an evidence path** for each exercise.

## What we will not claim

- Not clinically validated, not approved by CDSCO or anyone else. The plan is a draft for a therapist.
- Face results are a symmetry measure, not a House-Brackmann or eFACE grade. Facial exercise evidence after stroke is
  weak (one 99-patient RCT; a 2020 review rated evidence low quality). We say "may help", never "cures".
- The benchmark is oncology text; our product is stroke rehab. The benchmark proves the engine, not the clinical value.

## Validation path

1. Webcam vs goniometer agreement in about 30 patients (hand opening, elbow, shoulder to 90°; face symmetry vs a
   clinician's eFACE).
2. 20–40 patient feasibility pilot with a partner centre: adherence, safety events, therapist time per patient.
3. RCT with Fugl-Meyer UE and ARAT. Each step with ethics approval and CTRI registration.

## Regulation and data

- CDSCO's July 2026 software guidance decides scope by function; the claim wording sets the class. We keep the
  product a therapist-facing draft and the face/hand values as measurements, not diagnoses.
- DPDP Act: consent before upload; per-patient namespace; erase on request; report photos go to the OpenAI API only
  after an explicit consent tick, and the draft is checked by a person before saving.
- Hosting in an Indian region for institutional pilots.
