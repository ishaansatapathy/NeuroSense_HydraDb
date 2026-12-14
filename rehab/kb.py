"""
The curated rehab knowledge base: measurements a webcam can take, the impairments they indicate, the exercises that
target them, the evidence behind each exercise, and the precautions that block or modify an exercise.

Curated by hand from the research notes (reports/Graph RAG rehab performance push.md), not extracted by an LLM: in a
medical graph the edges that decide what a patient is told to do must be reviewable line by line. SelfGraph stores
these as typed facts in HydraDB (rehab/graph.py); the LLM extraction is used for the patient's reports.

Strength labels: "Strong" (guideline or meta-analysis), "Limited" (single RCT or small trials), "Programme"
(taken from a published programme such as GRASP, not from a trial of that movement), "Assessment item" (an item of a
clinical scale, used as practice), "None" (no evidence anchor found; kept for finger individuation practice).
Thresholds marked inferred=True are our own and need clinical review.
"""
from __future__ import annotations

EVIDENCE = {
    "ev:grasp": dict(title="GRASP programme and its RCT (Harris et al., Stroke 2009)", year=2009, design="RCT", n=103,
                     strength="Limited", url="https://neurorehab.med.ubc.ca/grasp/",
                     quote="A self-administered graded arm programme added to inpatient care improved upper-limb function."),
    "ev:lang2009": dict(title="Lang et al., repetitions in usual stroke therapy", year=2009, design="Observational",
                        strength="Limited", url="https://pubmed.ncbi.nlm.nih.gov/19801058/",
                        quote="Usual therapy delivered about 32 upper-limb repetitions per session."),
    "ev:lang2016": dict(title="Lang et al., dose-response trial", year=2016, design="RCT", strength="Limited",
                        url="https://pubmed.ncbi.nlm.nih.gov/27447365/",
                        quote="No dose-response was found between higher repetition doses and arm outcome."),
    "ev:aha2026": dict(title="AHA/ASA adult stroke rehabilitation guideline (Richards et al.)", year=2026,
                       design="Guideline", strength="Strong", url="https://doi.org/10.1161/STR.0000000000000536",
                       quote="Overhead pulley exercise: Class 3 (Harm) with shoulder subluxation, weakness or pain. "
                             "Mirror therapy with conventional therapy: Class 2a. (Read via press coverage; check the full table.)"),
    "ev:csbpr_shoulder": dict(title="Canadian Stroke Best Practices, shoulder pain", year=2023, design="Guideline",
                              strength="Strong",
                              url="https://www.strokebestpractices.ca/recommendations/stroke-rehabilitation-delivery/2-shoulder-pain-and-complex-regional-pain-syndrome",
                              quote="Overhead pulleys should not be used; protect the hemiplegic shoulder."),
    "ev:wee2014": dict(title="Trunk restraint for upper-limb recovery, meta-analysis of 6 RCTs (Wee et al.)", year=2014,
                       design="SR/MA", strength="Limited",
                       url="https://eprints.soton.ac.uk/362291/",
                       quote="Moderate effect on Fugl-Meyer arm score in chronic stroke; no significant effect on arm function."),
    "ev:drinking": dict(title="Drinking task kinematics: three trials are reliable", year=2021, design="Measurement study",
                        strength="Limited", url="https://www.ncbi.nlm.nih.gov/pmc/articles/PMC8207615/",
                        quote="Movement time and smoothness of the drinking task are reliable from three trials."),
    "ev:amprimo2024": dict(title="MediaPipe hand open-close timing validation (Amprimo et al.)", year=2024,
                           design="Measurement study", strength="Limited",
                           url="https://iris.polito.it/retrieve/handle/11583/2991277/731065",
                           quote="Open-close timing from MediaPipe agreed with reference in healthy and Parkinson's cohorts (not stroke)."),
    "ev:trackul": dict(title="Track-UL webcam upper-limb tracking", year=2026, design="Measurement study",
                       strength="Limited", url="https://pmc.ncbi.nlm.nih.gov/articles/PMC13160480/",
                       quote="Side-view shoulder angles agreed closely with reference (ICC 0.97-0.99); 48% of home videos usable."),
    "ev:kusunose2025": dict(title="Forearm rotation from 2D hand landmarks (Kusunose et al.)", year=2025,
                            design="Measurement study", strength="Limited", url="https://www.mdpi.com/2076-3417/15/19/10527",
                            quote="About 5 degrees error in 20 healthy adults with the camera within 30 degrees; no stroke data."),
    "ev:mirror_cochrane": dict(title="Cochrane review: mirror therapy after stroke (Thieme et al.)", year=2018,
                               design="SR/MA", strength="Strong",
                               url="https://www.cochranelibrary.com/cdsr/doi/10.1002/14651858.CD008449.pub3/full",
                               quote="Mirror therapy improved motor function (SMD 0.47) as an adjunct to usual care."),
    "ev:coupar2010": dict(title="Cochrane review: simultaneous bilateral training (Coupar et al.)", year=2010,
                          design="SR/MA", strength="Strong",
                          url="https://www.cochrane.org/evidence/CD006432_simultaneous-bilateral-training-improving-arm-function-after-stroke",
                          quote="No effect of simultaneous bilateral training compared with usual care across 18 studies."),
    "ev:saygili2024": dict(title="Tele-modified CIMT RCT (Saygili et al.)", year=2024, design="RCT", strength="Limited",
                           url="https://www.ncbi.nlm.nih.gov/pmc/articles/PMC11177030/",
                           quote="Therapist-led tele-mCIMT, 90 min/day, 5 days/week for 3 weeks."),
    "ev:fma": dict(title="Fugl-Meyer Assessment, upper extremity items", year=1975, design="Assessment scale",
                   strength="Assessment item", url="https://pubmed.ncbi.nlm.nih.gov/1135616/",
                   quote="Scale items (synergies, wrist, hand, coordination/speed) used here as practice movements."),
    "ev:konecny2011": dict(title="Orofacial exercise for central facial palsy after stroke, RCT (Konecny et al.)",
                           year=2011, design="RCT", n=99, strength="Limited",
                           url="https://www.medicaljournals.se/jrm/content/abstract/10.2340/16501977-0645",
                           quote="Four weeks of orofacial therapy improved facial movement in subacute stroke."),
    "ev:face_mirror2017": dict(title="Tablet mirror therapy with orofacial exercise, RCT", year=2017, design="RCT", n=21,
                               strength="Limited", url="https://pmc.ncbi.nlm.nih.gov/articles/PMC5532339",
                               quote="Small randomised study of mirror feedback during orofacial exercise after stroke."),
    "ev:cfp_review2020": dict(title="Systematic review: rehabilitation of central facial palsy", year=2020, design="SR",
                              strength="Limited", url="https://www.frontiersin.org/articles/10.3389/fneur.2020.00222/full",
                              quote="13 studies all reported improvement, but evidence quality was low and risk of bias high."),
    "ev:facial_retraining": dict(title="Facial neuromuscular retraining guidance (Stanford, URMC, Physiopedia)", year=2024,
                                 design="Clinical guidance", strength="Programme",
                                 url="https://med.stanford.edu/ohns/OHNS-healthcare/facialnervecenter/facial-rehabilitation.html",
                                 quote="Small, isolated, slow movements with mirror feedback; avoid forceful whole-face effort; "
                                       "electrical stimulation alone is not recommended."),
    "ev:face_mediapipe": dict(title="MediaPipe 478-landmark facial asymmetry measurement", year=2026,
                              design="Measurement study", strength="Limited", url="https://www.mdpi.com/2306-5354/13/4/426",
                              quote="Automated left-right asymmetry from landmarks was reproducible and robust to head rotation; "
                                    "not validated against House-Brackmann or eFACE."),
    "ev:befast": dict(title="BE-FAST vs FAST systematic review", year=2024, design="SR", strength="Limited",
                      url="https://pure.ulster.ac.uk/en/publications/be-fast-vs-fast-in-prehospital-stroke-recognition-a-systematic-re/",
                      quote="BE-FAST sensitivity 91% vs 76% for FAST, with lower specificity."),
    "ev:brady2016": dict(title="Cochrane review: speech and language therapy for aphasia after stroke (Brady et al.)",
                         year=2016, design="SR/MA", strength="Strong",
                         url="https://www.cochrane.org/evidence/CD000425_speech-and-language-therapy-aphasia-following-stroke",
                         quote="Speech and language therapy improved functional communication compared with no therapy "
                               "(SMD 0.28, 27 comparisons, 1620 people); higher intensity and dose helped more, though more "
                               "people dropped out of the most intensive schedules."),
    "ev:bigcactus2019": dict(title="Big CACTUS RCT: self-managed computerised word-finding therapy", year=2019,
                             design="RCT", n=278, strength="Limited",
                             url="https://evidence.nihr.ac.uk/alert/computerised-speech-and-language-therapy-can-help-people-with-aphasia-find-words-following-a-stroke",
                             quote="Practised words were found 9.3 percentage points more often at 6 months than with "
                                   "attention control; everyday conversation measures did not improve."),
}

MEASUREMENTS = {
    # id: (name, how the webcam takes it, unit, threshold rule on affected/unaffected ratio, inferred threshold?)
    "m:open_close": ("Hand open-close cycles in 10 s", "fingertip-to-wrist distance cycles (MediaPipe Hands)", "cycles"),
    "m:finger_ext": ("Finger extension when opening", "mean fingertip-to-wrist distance at full open / hand size", "ratio"),
    "m:pinch": ("Thumb-index pinch", "thumb tip to index tip distance at closest", "ratio"),
    "m:shoulder_flex": ("Shoulder flexion angle (side view)", "hip-shoulder-elbow angle (MediaPipe Pose)", "deg"),
    "m:elbow_flex": ("Elbow flexion range", "shoulder-elbow-wrist angle range", "deg"),
    "m:wrist_ext": ("Wrist extension (side view)", "forearm vector vs hand vector", "deg"),
    "m:finger_nose": ("Finger-to-nose time, 5 reps", "index tip to nose tip cycles", "s"),
    "m:smile_excursion": ("Mouth-corner lift when smiling", "mouth-corner displacement rest to smile, each side (Face Mesh)", "ratio"),
    "m:mouth_rest_droop": ("Mouth-corner height at rest", "vertical offset of mouth corners vs eye line", "ratio"),
    "m:brow_raise": ("Eyebrow lift", "brow-to-eye distance change, each side", "ratio"),
    "m:eye_closure": ("Eye closure", "eyelid aperture at gentle closure, each side", "ratio"),
}

IMPAIRMENTS = {
    "imp:hand_opening": ("Weak hand opening (finger extension)", ["m:finger_ext", "m:open_close"]),
    "imp:grasp": ("Weak grasp", ["m:open_close"]),
    "imp:fine_motor": ("Poor finger individuation and pinch", ["m:pinch"]),
    "imp:wrist_ext": ("Weak wrist extension", ["m:wrist_ext"]),
    "imp:forearm_rot": ("Limited forearm rotation", []),
    "imp:elbow": ("Limited elbow control", ["m:elbow_flex"]),
    "imp:shoulder_flex": ("Limited shoulder flexion", ["m:shoulder_flex"]),
    "imp:reach": ("Limited reaching (with trunk compensation)", ["m:shoulder_flex", "m:elbow_flex"]),
    "imp:coordination": ("Slow or inaccurate coordination", ["m:finger_nose"]),
    "imp:lower_face": ("Lower-face weakness (central facial palsy)", ["m:smile_excursion", "m:mouth_rest_droop"]),
    "imp:upper_face": ("Forehead or eye-closure weakness (suggests peripheral palsy, not typical of stroke)",
                       ["m:brow_raise", "m:eye_closure"]),
    "imp:aphasia": ("Possible aphasia (language)", []),
    "imp:neglect": ("Possible one-sided neglect", []),
}

# Exercise: name, plain instruction, region, targets, dose, camera confidence, measurement, evidence, blocked-by
# precautions, status ("existing" = already in NeuroSense, "new" = added here, "replace" = replaces an existing one)
EXERCISES = {
    # ---- hand (existing NeuroSense poses, grouped) ----------------------------------------------------------------
    "ex:open_hand": dict(name="Open hand wide", plain="Open your hand as wide as you can. Hold 3 seconds.",
                         region="hand", targets=["imp:hand_opening"], dose="2x5, build to 4x10 (GRASP)",
                         camera="High", measure="m:finger_ext", evidence=["ev:grasp", "ev:fma"], blocked_by=[],
                         status="existing", neurosense_ids=["open_hand", "spread_wide", "relaxed_spread", "flat_hand", "stop_hand"]),
    "ex:fist": dict(name="Make a fist", plain="Close your hand slowly into a fist, then open.", region="hand",
                    targets=["imp:grasp"], dose="2x5, build to 4x10 (GRASP)", camera="High", measure="m:open_close",
                    evidence=["ev:grasp", "ev:fma"], blocked_by=[], status="existing", neurosense_ids=["fist", "half_fist", "claw"]),
    "ex:pinch": dict(name="Thumb-finger pinch", plain="Touch your thumb to your first finger. Let go.", region="hand",
                     targets=["imp:fine_motor"], dose="2x5 each finger", camera="High", measure="m:pinch",
                     evidence=["ev:grasp", "ev:fma"], blocked_by=[], status="existing",
                     neurosense_ids=["pinch", "pinch_wide", "ok_sign", "tripod_grasp", "lateral_pinch"]),
    "ex:finger_count": dict(name="Finger counting (individuation)", plain="Show one finger, then two, up to five.",
                            region="hand", targets=["imp:fine_motor"], dose="2 rounds", camera="Medium",
                            measure="m:pinch", evidence=["ev:fma"], blocked_by=[], status="existing",
                            neurosense_ids=["point", "index_only", "number_one", "number_two", "number_three", "number_four",
                                            "number_five", "thumb_out", "thumbs_up", "peace_sign", "shaka", "rock_on"],
                            note="thumbs_up, peace_sign, shaka and rock_on have no evidence anchor of their own; "
                                 "kept as finger individuation practice."),
    "ex:open_close_timed": dict(name="Fast open-close, 10 seconds", plain="Open and close your hand as fast as you can for 10 seconds.",
                                region="hand", targets=["imp:hand_opening", "imp:grasp", "imp:coordination"],
                                dose="3 trials", camera="High", measure="m:open_close",
                                evidence=["ev:fma", "ev:amprimo2024"], blocked_by=["prec:high_tone"], status="new"),
    # ---- wrist / forearm ------------------------------------------------------------------------------------------
    "ex:wrist_ext": dict(name="Wrist lift, forearm on table", plain="Rest your arm on the table. Lift your hand up at the wrist.",
                         region="wrist", targets=["imp:wrist_ext"], dose="2x5, build to 3x10", camera="Medium",
                         measure="m:wrist_ext", evidence=["ev:grasp"], blocked_by=[], status="replace",
                         replaces="wrist_circle"),
    "ex:forearm_turn": dict(name="Palm up, palm down", plain="Elbow at your side. Turn your palm up, then down.",
                            region="forearm", targets=["imp:forearm_rot"], dose="2x10", camera="Low",
                            measure=None, evidence=["ev:fma", "ev:kusunose2025"], blocked_by=[], status="new",
                            note="Scored only as full / partial / none: 2D rotation is unreliable."),
    # ---- elbow / shoulder / reach -------------------------------------------------------------------------------------
    "ex:elbow_flex": dict(name="Bend and straighten elbow", plain="Bend your elbow, bring your hand to your shoulder, straighten.",
                          region="elbow", targets=["imp:elbow"], dose="2x10", camera="High", measure="m:elbow_flex",
                          evidence=["ev:grasp", "ev:fma"], blocked_by=[], status="existing", neurosense_ids=["elbow_flex"]),
    "ex:shoulder_flex90": dict(name="Arm to the front, up to shoulder height",
                               plain="Lift your arm in front of you, only up to shoulder height. Lower slowly.",
                               region="shoulder", targets=["imp:shoulder_flex"], dose="2x5, build to 3x10; 3 s up, 3 s down",
                               camera="High", measure="m:shoulder_flex", evidence=["ev:grasp", "ev:trackul", "ev:aha2026"],
                               blocked_by=["prec:shoulder_pain"], status="replace", replaces="arm_raise",
                               note="Capped at 90 degrees. Overhead only with therapist clearance."),
    "ex:shoulder_abduct": dict(name="Arm out to the side, up to shoulder height", plain="Lift your arm out to the side, up to shoulder height.",
                               region="shoulder", targets=["imp:shoulder_flex"], dose="2x5", camera="High",
                               measure="m:shoulder_flex", evidence=["ev:fma", "ev:aha2026"], blocked_by=["prec:shoulder_pain"],
                               status="existing", neurosense_ids=["shoulder_abduct"]),
    "ex:table_push": dict(name="Table push-up", plain="Hands flat on the table. Push down and lift yourself a little.",
                          region="elbow", targets=["imp:elbow"], dose="x5, build to 3x10", camera="High", measure="m:elbow_flex",
                          evidence=["ev:grasp"], blocked_by=["prec:shoulder_pain", "prec:cardiac_limit"], status="new"),
    "ex:hand_to_mouth": dict(name="Cup to mouth", plain="Lift a light empty cup to your mouth and back.", region="task",
                             targets=["imp:reach", "imp:elbow"], dose="3 timed trials, then 2x5", camera="High",
                             measure="m:elbow_flex", evidence=["ev:drinking"], blocked_by=[], status="new"),
    "ex:trunk_reach": dict(name="Reach forward, back on the chair", plain="Keep your back on the chair. Reach to the target in front of you.",
                           region="trunk", targets=["imp:reach"], dose="3 rounds of 5", camera="Medium",
                           measure="m:shoulder_flex", evidence=["ev:wee2014"], blocked_by=["prec:shoulder_pain"], status="new",
                           note="No straps at home. Side view needed to see trunk lean."),
    "ex:finger_nose": dict(name="Finger to nose", plain="Touch your nose, then touch the target. 5 times.", region="coordination",
                           targets=["imp:coordination"], dose="5 per side", camera="High", measure="m:finger_nose",
                           evidence=["ev:fma"], blocked_by=[], status="new"),
    # ---- programmes (features, not scored movements) --------------------------------------------------------------------
    "ex:mirror": dict(name="Mirror practice", plain="Move your good hand while watching it in the mirror view.", region="programme",
                      targets=["imp:hand_opening", "imp:grasp", "imp:wrist_ext"], dose="about 30 min/day in home trials",
                      camera="n/a", measure=None, evidence=["ev:mirror_cochrane", "ev:aha2026"], blocked_by=["prec:neglect"],
                      status="new", note="Webcam virtual mirror is experimental: not trialled against a mirror box."),
    # ---- face (central facial palsy after stroke) -----------------------------------------------------------------------
    "ex:face_smile": dict(name="Gentle smile, hold 5 s", plain="Smile gently. Hold for 5 seconds. Relax.", region="face",
                          targets=["imp:lower_face"], dose="3-5 exercises, twice a day", camera="Medium",
                          measure="m:smile_excursion", evidence=["ev:konecny2011", "ev:cfp_review2020", "ev:facial_retraining"],
                          blocked_by=[], status="new"),
    "ex:face_lip_pucker": dict(name="Pucker lips", plain="Push your lips forward like a kiss. Hold 5 seconds.", region="face",
                               targets=["imp:lower_face"], dose="5 reps, twice a day", camera="Medium",
                               measure="m:smile_excursion", evidence=["ev:konecny2011", "ev:facial_retraining"],
                               blocked_by=[], status="new"),
    "ex:face_cheek_puff": dict(name="Puff cheeks", plain="Fill your cheeks with air. Hold. Let it out slowly.", region="face",
                               targets=["imp:lower_face"], dose="5 reps, twice a day", camera="Low", measure=None,
                               evidence=["ev:konecny2011"], blocked_by=[], status="new"),
    "ex:face_mirror": dict(name="Face mirror feedback", plain="Watch your face on screen. Make both sides move the same, slowly.",
                           region="face", targets=["imp:lower_face"], dose="with each face exercise", camera="Medium",
                           measure="m:smile_excursion", evidence=["ev:face_mirror2017", "ev:facial_retraining"],
                           blocked_by=[], status="new"),
    # ---- language (aphasia): practice alongside a speech and language therapist, not measured by the camera -------------
    "ex:word_finding": dict(name="Picture naming practice", plain="Look at the picture and say its name. Practise the same "
                            "set of words every day.", region="speech", targets=["imp:aphasia"],
                            dose="daily, with words chosen by the speech therapist", camera="n/a", measure=None,
                            evidence=["ev:bigcactus2019", "ev:brady2016"], blocked_by=[], status="new",
                            note="Gains were on the practised words; conversation did not improve in the trial. Needs a "
                                 "speech and language therapist to choose the words."),
    "ex:slt_homework": dict(name="Speech therapist's home practice", plain="Do the naming, repeating and understanding "
                            "tasks your speech therapist set.", region="speech", targets=["imp:aphasia"],
                            dose="as set by the speech therapist; more practice helped more in trials", camera="n/a",
                            measure=None, evidence=["ev:brady2016"], blocked_by=[], status="new"),
}

PRECAUTIONS = {
    # id: (name, what it does to the plan) -- applied by deterministic code in rehab/rules.py, never by the LLM
    "prec:befast": ("Stroke warning-sign check before every session",
                    "Ask BE-FAST questions first; any yes ends the session and shows the emergency call screen."),
    "prec:bleeding": ("Bleeding / bruising risk (blood thinner)",
                      "No resistance bands or weights; stop and report new bruising or bleeding."),
    "prec:fall_risk": ("Fall risk (sedative, diuretic, dizziness or recent falls)",
                       "Seated exercises only; no standing work unless a clinician enables it."),
    "prec:cardiac_rhythm": ("Irregular or fast heart rhythm",
                            "Light intensity only; stop on palpitations, chest pain, breathlessness or dizziness; "
                            "heart-rate limit set by the clinician."),
    "prec:cardiac_limit": ("Severe valve disease or heart failure", "No weight-bearing pushes; cardiologist clearance for more."),
    "prec:fatigue": ("Fatigue risk (low sodium, thyroid, sedatives)", "Short sessions (10-15 min) with rests."),
    "prec:shoulder_pain": ("Shoulder pain or subluxation", "No overhead or weight-bearing work on that arm."),
    "prec:high_tone": ("High muscle tone (spasticity)", "Slow holds, not fast repetitions."),
    "prec:neglect": ("Possible one-sided neglect", "Keep targets and counters centre-right; mirror mode off until checked."),
    "prec:aphasia": ("Possible aphasia", "Pictures and spoken instructions; short sentences."),
    "prec:peripheral_face": ("Forehead also weak: may not be a stroke-type palsy",
                             "Face exercises paused; ask the doctor to check for a peripheral (Bell's-type) palsy."),
}

# Lesion site -> what it usually affects. Used to form hypotheses that the camera then confirms or rejects.
LESION_SITES = {
    "site:left_mca": ("Left middle cerebral artery territory",
                      ["imp:hand_opening", "imp:grasp", "imp:shoulder_flex", "imp:lower_face", "imp:aphasia"], "right"),
    "site:right_mca": ("Right middle cerebral artery territory",
                       ["imp:hand_opening", "imp:grasp", "imp:shoulder_flex", "imp:lower_face", "imp:neglect"], "left"),
    "site:left_capsule": ("Left internal capsule / gangliocapsular", ["imp:hand_opening", "imp:grasp", "imp:lower_face"], "right"),
    "site:right_capsule": ("Right internal capsule / gangliocapsular", ["imp:hand_opening", "imp:grasp", "imp:lower_face"], "left"),
    "site:right_parietal": ("Right parietal", ["imp:neglect"], "left"),
    "site:left_parietal": ("Left parietal", ["imp:coordination"], "right"),
}
