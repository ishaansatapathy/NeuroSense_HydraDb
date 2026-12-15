# Upper-limb stroke assessment scales vs. what a webcam + MediaPipe can measure (as of Dec 2026)

Scope: adult stroke, upper limb. Ordinary RGB webcam/phone, MediaPipe Hand Landmarker (21 keypoints/hand), Pose Landmarker (BlazePose, 33 keypoints), Face Landmarker. No depth camera, no wearables.

## 1. FMA-UE: every item, scoring, licence, and what a camera can see

### Takeaway
The FMA-UE motor part has 33 scored items worth 66 points: A shoulder/elbow/forearm 36, B wrist 10, C hand 14, D coordination/speed 6. Sensation (H, 12), passive joint motion (I, 24) and joint pain (J, 24) are separate. Each item is scored 0/1/2. The protocol is free for non-commercial clinical or research use. Commercial use is not covered by that grant, so a commercial app needs explicit permission. A webcam can plausibly observe about half the motor items: gross synergy and range items, mass flexion/extension, timing in D. It cannot observe the reflex items, "against resistance/tug" grades, sensation, passive range or pain.

### Cited findings
**Source:** official FMA-UE protocol, University of Gothenburg, "Approved by Fugl-Meyer AR 2010, updated 2024-01-17" ([PDF](https://www.gu.se/sites/default/files/2024-01/FM-UE%20eng%2024-01-17%20PROTOCOL.pdf); landing page [gu.se FMA](https://www.gu.se/en/neuroscience-physiology/fugl-meyer-assessment)). Original citation: Fugl-Meyer AR et al., Scand J Rehabil Med 1975;7:13-31.

**A. Upper extremity, sitting (max 36)**
- **I. Reflex activity (max 4).** Flexors (biceps and/or finger flexors) and extensors (triceps) are scored 0 or 2. These are tendon-tap reflexes. — [protocol](https://www.gu.se/sites/default/files/2024-01/FM-UE%20eng%2024-01-17%20PROTOCOL.pdf)
- **II. Volitional movement within synergies, without gravitational help (max 18).** Each item is scored none 0 / partial 1 / full 2.
  - Flexor synergy (hand from contralateral knee to ipsilateral ear) has six items: shoulder retraction, elevation, abduction (90°), external rotation; elbow flexion; forearm supination.
  - Extensor synergy (ear to contralateral knee) has three items: shoulder adduction/internal rotation; elbow extension; forearm pronation. — [protocol](https://www.gu.se/sites/default/files/2024-01/FM-UE%20eng%2024-01-17%20PROTOCOL.pdf)
- **III. Movement mixing synergies, without compensation (max 6).**
  - Hand to lumbar spine: 0 = hand stays in front of the ASIS; 1 = hand passes behind the ASIS; 2 = hand reaches the lumbar spine.
  - Shoulder flexion 0-90° with elbow at 0° and forearm in mid-position: 0 = immediate abduction or elbow flexion; 1 = this happens during the movement; 2 = full 90° without it.
  - Pronation-supination with elbow at 90° and shoulder at 0°: 0 = none or start position impossible; 1 = limited; 2 = full while keeping the start position. — [protocol](https://www.gu.se/sites/default/files/2024-01/FM-UE%20eng%2024-01-17%20PROTOCOL.pdf)
- **IV. Movement with little or no synergy (max 6).**
  - Shoulder abduction 0-90° with elbow at 0° and forearm pronated (0 = immediate supination or elbow flexion; 2 = keeps extension and pronation).
  - Shoulder flexion 90-180° with elbow at 0° (2 = reaches 180° with no abduction or elbow flexion).
  - Pronation/supination with elbow at 0° and shoulder at about 30° flexion. — [protocol](https://www.gu.se/sites/default/files/2024-01/FM-UE%20eng%2024-01-17%20PROTOCOL.pdf)
- **V. Normal reflex activity (max 2).** Assessed only if IV scores the full 6. Biceps, triceps and finger-flexor reflexes are rated hyper 0 / lively 1 / normal 2. — [protocol](https://www.gu.se/sites/default/files/2024-01/FM-UE%20eng%2024-01-17%20PROTOCOL.pdf)

**B. Wrist (max 10).** The examiner may support the elbow but not the wrist. Passive range of motion is checked first.
- Stability at 15° dorsiflexion, with elbow at 90°: 0 = less than 15° active; 1 = 15° but no resistance tolerated; 2 = holds against resistance.
- Repeated dorsiflexion/volar flexion, with elbow at 90°: 0 / 1 limited / 2 full and smooth.
- Stability at 15° dorsiflexion, with elbow at 0°.
- Repeated dorsiflexion/volar flexion, with elbow at 0°.
- Circumduction: 0 / 1 jerky or incomplete / 2 complete and smooth. — [protocol](https://www.gu.se/sites/default/files/2024-01/FM-UE%20eng%2024-01-17%20PROTOCOL.pdf)

**C. Hand (max 14).** The elbow is supported at 90°, the hand is compared with the unaffected hand, and the examiner places the objects.
- Mass flexion, from full active or passive extension: 0/1/2.
- Mass extension, from full active or passive flexion: 0/1/2.
- Hook grasp (PIP and DIP flexed, MCP II-V extended): 0 / 1 holds the position but weak / 2 holds against resistance.
- Thumb adduction (paper between thumb and 2nd MCP): 0 / 1 holds but not against a tug / 2 holds against a tug.
- Pincer grasp/opposition (pulp to pulp, pencil, tug upward): same grading.
- Cylinder grasp (small can).
- Spherical grasp (tennis ball). — [protocol](https://www.gu.se/sites/default/files/2024-01/FM-UE%20eng%2024-01-17%20PROTOCOL.pdf)

**D. Coordination/speed (max 6).** Finger-to-nose from knee, 5 times as fast as possible, eyes closed.
- Tremor: marked 0 / slight 1 / none 2.
- Dysmetria: pronounced or unsystematic 0 / slight and systematic 1 / none 2.
- Time compared with the unaffected side: 6 s or more slower = 0; 2-5 s slower = 1; less than 2 s difference = 2. — [protocol](https://www.gu.se/sites/default/files/2024-01/FM-UE%20eng%2024-01-17%20PROTOCOL.pdf)

**Non-motor sections**
- H. Sensation (max 12): light touch on the upper arm/forearm and palm; position sense at shoulder, elbow, wrist and thumb IP.
- I. Passive joint motion (max 24) and J. Joint pain during passive motion (max 24): shoulder flexion, abduction, external and internal rotation; elbow flexion and extension; forearm pronation and supination; wrist flexion and extension; finger flexion and extension. — [protocol](https://www.gu.se/sites/default/files/2024-01/FM-UE%20eng%2024-01-17%20PROTOCOL.pdf)

**Licence and supporting materials**
- **Licence:** "free to use in clinical or research settings for non-commercial purposes." Users must cite the 1975 paper and the web page, and permission is required for official translations. An international agreed FMA-UE manual (May 2026) and protocols in about 20 languages, including Hindi and Urdu, are on the site. — [gu.se FMA](https://www.gu.se/en/neuroscience-physiology/fugl-meyer-assessment)
- **Remote human scoring benchmark:** FMA-UE given remotely in Italy, with video, had intrarater ICC 0.972 and interrater ICC 0.981. — [PMC11678325](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC11678325/)
- **Existing automation of all 30 voluntary items** used an RGB-D (depth) sensor, not plain RGB. — [PMC9599696](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC9599696/)

### Inferences
This mapping is my own synthesis from the protocol and the validation evidence in sections 3-4. "Feasible" means a signal can be extracted. It does not mean the signal is clinically validated.

| FMA-UE item | Camera signal (MediaPipe) | Feasibility |
|---|---|---|
| A-I, A-V reflexes | none (needs a tendon tap and palpation) | Not measurable |
| A-II flexor synergy: shoulder elevation/retraction | Pose: shoulder y-rise normalised to shoulder width; retraction needs depth | Elevation partial; retraction poor (depth) |
| A-II shoulder abduction to 90°, elbow flexion | Pose: 2D shoulder/elbow angles (frontal view for abduction) | Good in plane (Track-UL ICC ≥0.97) |
| A-II shoulder external rotation, forearm supination/pronation | Hand landmarks: palm normal or orientation (wrist, index MCP, pinky MCP); Pose has no forearm-rotation joint | Fair to poor; rotational movement is weak for monocular cameras |
| A-II extensor synergy: elbow extension, adduction | Pose angles | Good (elbow), fair (adduction/internal rotation) |
| A-III hand to lumbar spine | Hand goes behind the body, so it is occluded | Poor; needs a side or rear view |
| A-III / A-IV shoulder flexion 0-90° and 90-180° with elbow straight; abduction 0-90° | Pose: sagittal or frontal 2D angle, plus elbow angle and "abduction during flexion" as an out-of-plane drift flag | Good for gross angle; the pass/fail "no abduction" check needs a second view |
| A-III / A-IV pronation/supination | Palm-normal sign flip from hand landmarks | Fair (binary full vs. limited); degrees are unreliable |
| B wrist stability at 15° dorsiflexion | Hand + pose: forearm vector vs. hand vector angle (lateral view) | Angle fair; "against resistance" not measurable |
| B repeated flexion/extension, circumduction | Wrist angle time series: range, smoothness (jerk, SPARC) | Range fair; smoothness feasible. Wrist agreement is poorest in moderate/severe stroke (ESOC 2026) |
| C mass flexion / mass extension | Hand: summed finger flexion, fingertip-to-palm distance | Good for open/closed state. A tight fist causes self-occlusion and fingertip error is largest |
| C hook grasp | Hand: PIP/DIP flexed with MCP extended | Posture fair (MCP angles weakest in MediaPipe); "against resistance" not measurable |
| C thumb adduction, pincer, cylinder, spherical | Hand pose classification of the grasp shape; object in hand adds occlusion | Shape partial; "against a tug" not measurable. Model card rules out hands holding occluding objects |
| D tremor | Pose/hand landmark oscillation spectrum (4-12 Hz needs 25-30+ fps) | Feasible to detect; severity grading unvalidated |
| D dysmetria | Fingertip-to-nose-tip distance at end-point (Face + Hand) | Feasible in principle; unvalidated |
| D time vs. unaffected side | Cycle segmentation and timing of 5 reps per side | Good (timing is robust) |
| H, I, J | sensation, passive ROM, pain | Not measurable by camera; patient self-report could cover pain |

Overall, roughly 14-18 of the 33 motor items have at least a partial camera proxy. None have been shown in a published study to reproduce FMA-UE item scores from plain RGB MediaPipe video.

### Gaps
- No ICC was found for a MediaPipe or RGB-only automated FMA-UE scorer. The closest work is RGB-D ([PMC9599696](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC9599696/)), a MediaPipe reaching proof-of-principle for a shortened FMA ([ResearchGate](https://www.researchgate.net/publication/397952994_Using_MediaPipe_to_track_upper-limb_reaching_movements_after_stroke_a_proof-of-principle_study); numbers not retrieved), and a 2026 exergame protocol with no results yet ([Wiley PRI](https://onlinelibrary.wiley.com/doi/10.1002/pri.70237)).
- Commercial-use terms for FMA-UE in a paid app are not stated on the website. The rights holder (Univ. of Gothenburg, Rehabilitation Medicine) needs to be contacted.

## 2. ARAT, Box and Block, Brunnstrom, MAS, Chedoke, WMFT: what each measures

### Takeaway
ARAT has 19 items in four subtests (grasp, grip, pinch, gross movement), each scored 0-3, maximum 57. It is object-based and timed. BBT counts blocks moved in 60 s. WMFT is a timed, criterion-rated task battery. CAHAI scores bilateral activities. Brunnstrom is an ordinal recovery-stage classification. MAS rates spasticity on passive stretch.

For a webcam, the useful signals are:
- **Timing and counts:** ARAT time limits, BBT block count, WMFT times. These are the most camera-friendly.
- **Synergy vs. isolated movement:** this maps to Brunnstrom stages.

MAS cannot be measured because it needs a passive stretch with felt resistance.

### Cited findings
- **ARAT structure:** 19 items in four subtests (grasp, grip, pinch, gross movement). Scores are 0 = no part performed, 1 = partly performed, 2 = completed with great difficulty or abnormally long, 3 = normal. Maximum 57. Items are ordered by difficulty, so the test can skip ahead or stop early. The standardized protocol is Yozbatiran, Der-Yeghiaian and Cramer 2008. Hands start palms-down on the table for grasp, grip and pinch, and pronated on the lap for gross movement. — [SRALab](https://www.sralab.org/rehabilitation-measures/action-research-arm-test); [StrokEngine](https://strokengine.ca/en/assessments/action-research-arm-test-arat/); [gu.se ARAT](https://www.gu.se/en/neuroscience-physiology/action-research-arm-test)
- **ARAT items:** blocks of several sizes, cricket ball and stone (grasp); pouring water between glasses, tubes, washer over a bolt (grip); ball bearing and marble pinches with different fingers (pinch); hand to behind head, top of head and mouth (gross). I did not verify the exact item list against Yozbatiran 2008. — [ClinicalTrials protocol appendix](https://cdn.clinicaltrials.gov/large-docs/28/NCT05672628/Prot_SAP_000.pdf)
- **ARAT reliability:** total-score ICC 0.965. Pinch is the lowest subtest (ICC 0.894). — [SRALab](https://www.sralab.org/rehabilitation-measures/action-research-arm-test)
- **Markerless capture during routine ARAT:** Unger, Lambercy, Gassert, Luft, Cotton, Easthope Awai (arXiv 2607.23608) used 47 sessions from 20 mixed-neurological patients covering 1,174 ARAT tasks. The authors report reconstruction "accurate and robust across impairment levels." Kinematic metrics kept detecting improvement after ARAT reached its ceiling. No numbers are given in the abstract. — [arXiv 2607.23608](https://arxiv.org/abs/2607.23608)
- **BBT:** measures unilateral gross manual dexterity as the number of blocks moved in 60 s. It is quick and cheap and is used in stroke. — [NCT05215795](https://clinicaltrials.gov/study/NCT05215795)
- **Computer-vision BBT:** Robinson, Gupta, Clark, Melnik, Fu, Shah used 136 BBT recordings from 48 healthy people and 7 people post-stroke, with monocular phone or camera video and no depth. Finger, arm and trunk joint angles were embedded with unsupervised methods. The embeddings separate healthy from stroke movement and distinguish patients who have equal BBT scores. No accuracy figures are in the abstract. — [arXiv 2603.29101](https://arxiv.org/abs/2603.29101)
- **The other scales:**
  - WMFT is timed and criterion-rated, was developed for CIMT trials, and measures the same construct as ARAT.
  - CAHAI takes about 25 minutes, has interrater reliability of about 0.98, and is free to use.
  - Brunnstrom stages run from flaccid (stage 1) through synergy to isolated movement, so they classify recovery stage rather than performance.
  - MAS rates tone/spasticity from 0 to 4, including grade 1+ (6 grades).
  - Guidelines list FMA, ARAT, BBT, CAHAI, the Nine Hole Peg Test and WMFT as recommended measures.
  - These descriptions come from a search summary of ClinicalTrials and PMC pages. They are secondary sources, so verify them against StrokEngine or SRALab. — [PMC4859525](https://pmc.ncbi.nlm.nih.gov/articles/PMC4859525); [NCT04777253](https://clinicaltrials.gov/study/NCT04777253)

### Inferences
| Scale | Construct (ICF level) | Camera-measurable proxy | Not measurable |
|---|---|---|---|
| ARAT | Activity: grasp, grip, pinch, gross arm (d440/d445) | Task completion, time to complete, gross movement items (hand to head/mouth) | Object weight, pinch force, small objects such as a 6 mm ball bearing (occluded and below resolution) |
| BBT | Activity: gross dexterity | Block-transfer count from hand trajectory crossing the partition; trunk lean | The physical box is required; overlapping blocks |
| WMFT | Activity: timed tasks plus functional ability rating | Task times (good), movement quality partial | Strength items (grip dynamometer, weight to box) |
| CAHAI | Activity: bilateral tasks | Bimanual role (which hand stabilises vs. manipulates) | Object-specific performance details |
| Brunnstrom | Impairment: synergy to isolated movement (b760) | Synergy coupling, e.g. elbow flexes when the shoulder abducts (correlation of joint angles) | Reflex and tone components |
| MAS | Impairment: tone (b735) | None. It needs passive stretch and felt resistance | Everything |
| Chedoke (CMSA impairment) | Impairment: stage of motor recovery | Similar to Brunnstrom-style movement tasks | Tone and pain components |

A sensible design treats the camera as a source of continuous kinematics: range of motion, smoothness, timing, compensation, and synergy coupling. These map onto scale constructs and onto ICF codes. The app should not claim to output ARAT, FMA or WMFT scores.

### Gaps
- The exact 19 ARAT items and their time thresholds were not verified against the Yozbatiran 2008 full text.
- Chedoke-McMaster Stroke Assessment (CMSA) vs. CAHAI: no primary source was fetched. The search returned CAHAI. CMSA details (7-stage arm/hand staging plus an activity inventory) are from background knowledge only.
- The MAS grade definitions were not fetched from a primary source.

## 3. Markerless video / MediaPipe validation: accuracy numbers

### Takeaway
For gross shoulder and elbow ROM in one plane, MediaPipe on a 2D phone or webcam agrees closely with Kinovea and IMUs:
- Track-UL 2026: ICC 0.97-0.99, bias within about ±1.3°, LoA mostly within about ±5-9°.
- Healthy-adult IMU study: about 2-3° error.

Accuracy degrades for wrist flexion, finger MCP/DIP angles, thumb, rotational and multi-planar movement. Home-video usability is a major real-world failure point: 52% of home videos were unusable in Track-UL.

### Cited findings
- **Track-UL (Lazem, Harris, Hall, Richards, Leveridge, Mansoubi, Xu, Newell, Lamb, Dawes; JMIR Rehabil Assist Technol 2026;13:e87128)**
  - Sample and tasks: 27 people with chronic stroke (21 M), mean age 60.6. Tasks were forward reach, abduction, hand-to-mouth and hand-to-head.
  - Setup: iPhone 13 Pro Max on a tripod at 90 cm height, 1.5 m away. Analysis was 2D. MediaPipe BlazePose (33 landmarks) with a dot-product angle calculation. Comparator was Kinovea 0.9.5 with markers.
  - ICC(2,1) vs. Kinovea: 0.98-0.99 in the lab (both sides) and 0.97-0.99 at home.
  - Bias: lab affected side −1.24 to 1.17°; home −1.29 to 0.39°.
  - LoA: lab affected side shoulder −5.07 to 5.05°, elbow −8.78 to 6.29°; home shoulder −6.21 to 3.62°.
  - Test-retest ICC: 0.84-0.98 (lab), 0.77-0.99 (home).
  - MDC: up to 14.77° (affected elbow).
  - Only 13/27 (48.1%) home videos were usable.
  - Stated limits: 2D, no depth, misses out-of-plane movement and whole-arm rotation.
  - The abstract and Table 2 LoA figures do not match, and the paper does not explain this.
  - — [PMC13160480](https://pmc.ncbi.nlm.nih.gov/articles/PMC13160480/); [DOI 10.2196/87128](https://doi.org/10.2196/87128)
- **ESOC 2026 abstract:** markerless capture tracked shoulder and elbow flexion well. Wrist flexion agreed worst, especially in moderate/severe stroke. Figures are from the search snippet; full numbers were not retrieved. — [Eur Stroke J suppl](https://academic.oup.com/esj/article/11/Supplement_1/i320/8669101)
- **Sensors 2026 (viewpoint-dependent tracking vs. optoelectronic):** single-camera RGB is adequate for gross ROM screening in planar tasks but not for multi-planar or rotational kinematics. This is from the search snippet; numbers were not retrieved. — [doi 10.3390/s26196248](https://doi.org/10.3390/s26196248)
- **In-browser MediaPipe Pose vs. IMU (healthy adults, Sensors 2026;26(16):5054)**
  - Angle agreement over 0-62°: median MAE 2.18°, RMSE 2.61°, LoA span 7.35°, Lin's CCC 0.956.
  - Error is proportional to angle (about 4.4% scale), so accuracy above 62° is not established.
  - Runs at 22-30 fps on laptops without a GPU. — [MDPI](https://www.mdpi.com/1424-8220/26/16/5054)
- **Finger joints**
  - MediaPipe index PIP vs. electrogoniometer: lateral view RMSE 4.22°, 92.7% within 5% error. Frontal view r = 0.92, but the authors judge the frontal view unsuitable for reliable finger angles and say reliability is not established. — [JBPE](https://jbpe.sums.ac.ir/article_51738.html); [ResearchGate](https://www.researchgate.net/publication/406951879_Validation_of_AI-Based_Finger_Joint_Angle_Estimation_Using_MediaPipe_and_OpenPose_during_Computer_Mouse_Use)
  - Markerless hand vs. goniometer (28 people, 56 hands): 24/32 ICC and Pearson parameters were very good to excellent. Four-finger MCP flexion was poor (ICC about 0.13-0.21). MediaPipe has no metacarpal landmarks, which reduces MCP accuracy. — [J Hand Ther review](https://www.jhandtherapy.org/article/S0894-1130(25)00068-7/fulltext); [PMC11274637](https://pmc.ncbi.nlm.nih.gov/articles/PMC11274637/)
  - Thumb radial abduction: MediaPipe-Hands vs. goniometer r = 0.84, judged "not accurate enough" alone (an ML correction was needed). — [PMC11540810](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC11540810/)
  - Preprint: bias increases from radial to ulnar digits and at the MCP and DIP joints. Manual goniometry itself has inconsistent inter-rater reliability. — [arXiv 2608.09735](https://arxiv.org/pdf/2608.09735)
- **Review:** MediaPipe is frequently combined with Azure Kinect depth in upper-limb stroke work. — [PMC13434098](https://pmc.ncbi.nlm.nih.gov/articles/PMC13434098/)

### Inferences
- Shoulder and elbow angles can be treated as "measurement-grade for screening", with about ±5-9° LoA at best.
- Wrist, forearm rotation, MCP and thumb measures should be "indicative only".
- Grasp-against-resistance items need a human.
- Change smaller than the MDC (up to about 15° at the elbow on the affected side) should not be reported as real improvement.
- Camera framing guidance is critical for home use, given 52% unusable home videos. Useful checks: a pre-flight check that the whole body is in frame, a distance check, and a side-view prompt.

### Gaps
- No stroke-population ICC was found for MediaPipe finger angles or for automated grasp-type classification.
- Full numeric results for the ESOC 2026, Sensors s26196248 and arXiv 2607.23608 studies were not retrieved.

## 4. Known MediaPipe limits (depth, occlusion, handedness, lighting, fairness, clinical edge cases)

### Takeaway
Official model documentation lists several limits:
- Gloves, hands holding occluding objects and heavy jewelry, tattoos or henna are out of scope.
- Blur, self-occlusion, low light and camera noise increase error.
- Fingertips have the largest error.
- Handedness flips with mirrored input.

The fairness evaluation shows a modest spread across skin tones (MNAE 4.53-6.21%) and regions (6.10-13.00%). There is no evaluation for age, stroke-affected hands, splints, contractures or missing digits.

### Cited findings
- **Hand Landmarker basics**
  - 21 keypoints per hand. World landmarks are in metres with the origin at the hand's geometric centre.
  - numHands defaults to 1.
  - Palm-detection, presence and tracking confidence thresholds each default to 0.5.
  - The palm detector re-runs when tracking is lost.
  - Trained on about 30K real images plus synthetic renders. — [Google AI Edge docs](https://developers.google.com/edge/mediapipe/solutions/vision/hand_landmarker)
- **Handedness**
  - Labels refer to "the subject's hands, not the viewer. Passing a horizontally mirrored image will invert these outputs." — [HandLandmarkerResult API](https://developers.google.com/edge/api/mediapipe/python/mp/tasks/vision/HandLandmarkerResult)
  - The legacy Hands solution assumed selfie-mirrored input. The handedness score is always ≥0.5 (the opposite label is cut off). — [mediapipe hands.md](https://github.com/google-ai-edge/mediapipe/blob/master/docs/solutions/hands.md)
- **Model card (Hand Tracking Lite/Full, Oct 2021, current hosted card)**
  - Intended use: AR, gesture and hand control. Out of scope: surveillance, "human life-critical decisions", crowds, gloves, hands holding occluding objects, heavy jewelry, tattoos or henna.
  - Known limits: blur, heavy self-occlusion, low light and low-end camera noise increase error. Error is lowest at the palm/MCP and highest at the fingertips.
  - Fairness (MNAE normalised to palm size, 2D):
    - Geography, 14 UN subregions, 700 images: 10.09% ± 1.73%, range 6.10-13.00% (human inter-annotator 6.0%).
    - Skin tone, 6 Fitzpatrick types, 420 images: 5.08% ± 0.72%, range 4.53-6.21% (human 3.8%).
    - Perceived gender: female 4.80%, male 5.38%.
  - Latency on Pixel 6: 17.12 ms CPU, 12.27 ms GPU. — [HF model card](https://huggingface.co/litert-community/MediaPipe-HandLandmarker-Full); [original PDF](https://huggingface.co/litert-community/MediaPipe-HandLandmarker-Full/blob/main/Model%20Card%20Hand%20Tracking%20%28Lite_Full%29%20with%20Fairness%20Oct%202021.pdf)
  - A secondary summary of the lite model gives skin-tone MNAE 5.67% ± 0.94%. — [mirror PDF](https://dcmpx.remotevs.com/com/googleapis/storage/SL/mediapipe-assets/Model%20Card%20Hand%20Tracking%20%28Lite%20Full%29%20with%20Fairness%20Oct%202021.pdf)
- **Pose depth in seated stroke patients**
  - Unger et al. discarded MediaPipe BlazePose z (depth) because it was unreliable for seated participants.
  - Hand compensations were dropped because MediaPipe could not detect them reliably.
  - Setup: 3 Logitech Brio webcams at 1080p and 60 fps, about 1.5 m away. — [PMC12660197](https://pmc.ncbi.nlm.nih.gov/articles/PMC12660197/)
- **Projection confound:** in a frontal view the shoulder rises with abduction even without a shrug, so shoulder-elevation detection is confounded. Off-axis camera angles and lighting were untested. — [Sensors 26/16/5054](https://www.mdpi.com/1424-8220/26/16/5054)
- **Track-UL 2D limits:** out-of-plane movement and whole-arm rotation are missed. Home framing failures left 52% of videos unusable. — [PMC13160480](https://pmc.ncbi.nlm.nih.gov/articles/PMC13160480/)

### Inferences
These are edge cases to design for.
- **Depth ambiguity**
  - Use 2D angles in the plane facing the camera, or prompt the user to turn side-on. Do not trust z.
  - Report movements toward or away from the camera (shoulder flexion in a frontal view) as "low confidence".
- **Fist and mass flexion occlusion:** fingertips hide behind the palm. Use fingertip-to-wrist and fingertip-to-MCP distances and "hand presence" rather than DIP angles. Flag frames where presence confidence drops.
- **Left/right mix-ups**
  - Fix the mirroring convention once.
  - Cross-check hand handedness against the nearest Pose wrist (pose landmarks 15/16 vs. hand landmark 0).
  - Lock the affected side from the user profile.
- **Lighting and blur:** low light and motion blur raise error. Enforce minimum brightness and shutter checks, and drop frames with low tracking confidence.
- **Frame rate**
  - 22-30 fps is typical for browser MediaPipe.
  - Tremor in pathological ranges (roughly 4-12 Hz, background knowledge) needs at least about 25 fps to avoid aliasing at the top of that range.
  - Fast finger-to-nose movements may blur.
- **Skin tone, age and clinical hands**
  - The skin-tone spread is modest, but no age, elderly-skin or stroke-hand evaluation exists.
  - Contracted, clawed or flaccid hands, oedema, splints, orthoses, gloves and bandages fall outside or at the edge of the training distribution. Splints and gloves are explicitly out of scope.
  - Missing or amputated fingers will still produce 21 landmarks: the model hallucinates digits.
  - Treat all of these as "unreliable, defer to clinician".
- **Medical use:** the model card's out-of-scope "human life-critical decisions" clause supports positioning the app as assistive monitoring, not diagnosis.

### Gaps
- No pose or face landmarker model card fairness numbers were retrieved, so Pose (BlazePose GHUM) fairness is not covered here.
- No published evaluation was found of MediaPipe on spastic or contracted hands, splints, tremor amplitude accuracy, or missing digits.
- No primary source was found on handedness flip rates under occlusion or fist poses.

## 5. Detecting compensatory movements (trunk lean, shoulder hike) from a single webcam

### Takeaway
Rule-based thresholds on MediaPipe Pose detect lateral trunk lean and head tilt very well in healthy adults (F1 about 0.9, sensitivity about 1.0). Shoulder elevation is detected poorly (F1 0.50-0.55). In stroke patients, learned classifiers work within a person (accuracy 0.92-0.95) but generalise poorly to new people (about 0.50-0.70). Trunk flexion (forward lean) toward the camera is a depth problem and has not been validated for monocular cameras.

### Cited findings
- **Pavlikov et al., Sensors 2026;26(16):5054 (healthy adults, n = 37, 621 reps, seated frontal abduction)**
  - Pipeline: MediaPipe Pose full (Tasks Vision v0.10.14) in the browser, one frontal webcam at eye level 2-2.5 m away.
  - Thresholds:
    - Incomplete elbow extension: minimum elbow angle below 153.4°.
    - Asymmetry: elevation difference of 13.2° or more.
    - Shoulder elevation: normalised rise of 0.174 shoulder-widths or more.
    - Trunk lean: 0.090 rad or more.
    - Head tilt: ear-line change of 6.4° or more.
    - A flag needs 250 ms of cumulative violation.
  - Per-sign F1 vs. two clinicians: trunk lean 0.92/0.92, head tilt 0.90/0.87, elbow 0.72/0.73, asymmetry 0.66/0.60, shoulder elevation 0.55/0.50.
  - Vs. consensus: macro-F1 0.78. Sensitivity/specificity: trunk lean 1.00/0.98, head tilt 0.97/0.985, shoulder 0.63/0.85, elbow 0.69/0.96, asymmetry 0.81/0.90.
  - Clinician kappa 0.84. Detection delay about 350-400 ms.
  - Limits: no stroke data, one exercise, camera angle untested, both arms must be visible. — [MDPI](https://www.mdpi.com/1424-8220/26/16/5054)
- **Unger et al., Front Med 2025 (20 stroke patients, drinking task)**
  - Setup: 3 webcams at 1080p/60 fps (0°, ±45°), BlazePose heavy, 2D. Optical motion capture as reference.
  - Only shoulder compensations were analysed (scapular elevation/hiking, abduction). Trunk was not analysed.
  - Within-participant CNN accuracy: 0.92-0.95.
  - Between-participant accuracy: raw keypoints about 0.5; custom features 0.43-0.63; best hybrid 0.70 (mild, close camera); optical motion capture itself 0.65-0.71.
  - Hand compensations were dropped as undetectable. — [PMC12660197](https://pmc.ncbi.nlm.nih.gov/articles/PMC12660197/)
- **SAM3D Body (preprint):** angular features from 3D body-model reconstruction detect compensation after stroke. Not peer reviewed. — [Research Square](https://www.researchsquare.com/article/rs-10520612/v1)
- **RGB-D trunk monitoring** gave visual feedback during robot-assisted reaching. It used a depth camera, not monocular RGB. — [PMC11174622](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC11174622/)

### Inferences
- Lateral trunk lean, head tilt and left/right asymmetry can be reliably flagged from a frontal webcam.
- Shoulder hike is unreliable in a frontal view during abduction. Compare against the patient's own unaffected-side or baseline shoulder-to-ear distance, using Face landmarks for the ear and jaw.
- Forward trunk flexion during reaching needs a side view. In a frontal view, a proxy is shoulder-width scale change or hip-to-shoulder vertical shrink.
- Per-patient calibration (a personal baseline) is supported by the within- vs. between-subject accuracy gap.

### Gaps
- No peer-reviewed study validates monocular trunk-flexion detection in stroke against motion capture with reported numbers.

## 6. Passive vs. active movement, and multiple hands or people in frame

### Takeaway
No study was found that uses video to separate patient-initiated (active) from caregiver-moved (passive) limb movement. The literature uses EMG or EEG for volition. With MediaPipe this has to be engineered from heuristics, and it remains a real risk of falsely credited exercise.

### Cited findings
- Passive rehabilitation does not involve the patient's volition. EMG and EEG are the established signals for detecting volitional (active) effort. EEG-EMG coherence was used to distinguish hand movements, but this is harder in stroke than in healthy subjects. — [PMC3652035](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC3652035/)
- Fusion of EMG and kinematic features gave 96.43% hand-pattern accuracy in post-stroke patients, vs. 83% (EMG only) and 84.71% (kinematics only). — search summary of a 2021 Frontiers study; [PMC8155590](https://pmc.ncbi.nlm.nih.gov/articles/PMC8155590) (not verified directly)
- Egocentric (head-worn) video can detect hand use and hand role (manipulation vs. stabilisation) at home after stroke, with hand detection as a core subproblem. — [PMC10566743](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC10566743/); [PMC8055062](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC8055062/)
- Hand Landmarker numHands defaults to 1. The model card lists "counting hands in crowds" as out of scope. — [Google docs](https://developers.google.com/edge/mediapipe/solutions/vision/hand_landmarker); [HF model card](https://huggingface.co/litert-community/MediaPipe-HandLandmarker-Full)

### Inferences
Possible heuristics, all unvalidated:
- **Set numHands ≥ 3 and Pose num_poses ≥ 2.** Any third hand, or any second pose/face, means "assisted or multi-person". Pause scoring or label the session "assisted".
- **Tie each hand to a pose wrist:** associate each detected hand with the nearest pose wrist of the patient's own skeleton. If a hand's wrist is not attached to the patient's forearm chain, it belongs to someone else.
- **Contact check:** if a foreign hand's landmarks overlap or touch the patient's affected hand or forearm during movement, the movement is probably passive.
- **Kinematic signature:** passive movement tends to be smoother, more uniform in speed, and lacks the patient's typical tremor or jerk. This is weak evidence only.
- **Clinical framing:** FMA-UE section I already contains passive ROM. An "assisted" tag could feed passive-ROM tracking instead of active-movement scores.

The patient's own unaffected hand assisting the affected hand (self-assisted movement) is a further edge case. Both hands then belong to the same pose, so the app needs a "both hands in contact" detector.

### Gaps
- No peer-reviewed video-only method for active vs. passive detection was found.
- No study was found on MediaPipe tracking quality when a therapist's hands overlap the patient's.

## 7. Vocabularies for a graph schema: ICF, MeSH, SNOMED CT/UMLS licensing in India

### Takeaway
ICF provides a natural, free three-level schema that maps from camera signals to scales and exercises:
- **Body functions (b7xx):** b710 joint mobility, b730 muscle power, b735 tone, b760 voluntary movement control, b765 involuntary movements.
- **Activities (d4xx):** d440 fine hand use, d445 hand and arm use, d430 lifting/carrying.
- **Structures:** s730 upper extremity.

SNOMED CT is free to use within India (MoHFW national licence via NRCeS, C-DAC Pune), but an Affiliate Licence via MLDS is still required. Use outside India in non-member countries incurs fees.

### Cited findings
- **d440 Fine hand use:** "picking up, grasping, manipulating and releasing" small objects with the hand, fingers and thumb. Subcodes d4400-d4403, d4408 and d4409. — [REHADAT-ICF d440](https://www.rehadat-icf.de/en/klassifikation/aktivitaeten-partizipation/d4/d440/)
- **d445 Hand and arm use:** coordinated actions to move or manipulate objects with hands and arms, such as pulling, pushing, reaching, turning or twisting the hands or arms, throwing and catching. Excludes d440. Subcodes include d4455 catching and d4459 unspecified. — [REHADAT-ICF d445](https://www.rehadat-icf.de/en/klassifikation/aktivitaeten-partizipation/d4/d445/); [UMIN d4459](https://plaza.umin.ac.jp/~haruna/icf_eng/d/d4459w1.htm)
- **ICF Core Sets for stroke** (Geyh et al., J Rehabil Med 2004;36 suppl 44): the Comprehensive set has 130 second-level categories and the Brief set has 18. — [Medical Journals Sweden](https://medicaljournals.se/jrm/content/abstract/10.1080/16501960410016776); [PDF copy](https://geriatrictoolkit.missouri.edu/reimbursement/documentation/icf/ICF-Core-Set-Stroke.pdf)
- **SNOMED CT in India**
  - India is a SNOMED International member (March 2014 per SNOMED, April 2014 per NRCeS, a minor conflict).
  - "MoH&FW... has made SNOMED CT freely available for all use within India. An Affiliate License is required for use of SNOMED CT in India", obtained through the MLDS portal.
  - NRCeS at C-DAC Pune is the National Release Centre and also publishes India extensions (drug, AYUSH, geo-location).
  - NRCeS does not process licences for other countries. Affiliates using it in non-member countries pay annual fees to SNOMED International. — [NRCeS FAQ](https://www.nrces.in/faqs); [NRCeS SNOMED CT](https://www.nrces.in/standards/snomed-ct); [SNOMED India](https://www.snomed.org/members/india); [SNOMED licence FAQ](https://ihtsdo.freshdesk.com/support/solutions/articles/4000217735-what-license-do-i-need-in-order-to-use-snomed-ct-and-where-do-i-get-it-)
- **UMLS/SNOMED via NLM:** NLM's SNOMED licensing page exists. — [NLM](https://www.nlm.nih.gov/healthit/snomedct/snomed_licensing.html); [NLM affiliate FAQ](https://nlm.nih.gov/research/umls/Snomed/affiliate_report/faq.html) (content not fetched; see Gaps)

### Inferences
Proposed graph links (a synthesis, not sourced):
- **Camera signal to ICF**
  - Shoulder/elbow ROM → b710 (and b7101 for multiple joints).
  - Inability to move out of synergy → b760 (control of voluntary movement).
  - Tremor or oscillation → b765.
  - Grasp completion → d440. Reach, hand-to-mouth, BBT → d445.
- **Scale to ICF**
  - FMA-UE A-D → b710/b730/b760.
  - MAS → b735.
  - ARAT, BBT, WMFT, CAHAI → d440/d445 (d430 for the WMFT lift items).
- **Exercise to ICF target:** for example, "wrist extension holds" → b710/b730, and "cup-to-mouth practice" → d445/d550/d560.

Further notes:
- For a hackathon in India, use ICF codes as primary node IDs. They avoid licence friction. SNOMED CT IDs can be added as optional cross-references because use within India is free, but the Affiliate Licence registration through MLDS must still be done.
- MeSH (e.g. "Stroke Rehabilitation", "Upper Extremity", "Hand Strength", "Muscle Spasticity") is useful for linking to PubMed literature nodes.

### Gaps
- **b-code wording not verified:** the exact WHO ICF titles and definitions for b710, b730, b735, b760, b765, s730 and d430 were not fetched. The titles above are from background knowledge and should be checked in the WHO ICF browser (https://apps.who.int/classifications/icfbrowser/), which did not render via the fetch tool.
- **Stroke core set membership:** it was not confirmed whether d440, d445 and the b7 codes are in the stroke Comprehensive or Brief Core Set. The retrieved excerpt did not show them.
- **ICF licence:** not verified. It is commonly cited as CC BY-ND 3.0 IGO, which would restrict publishing modified versions, but no source was found in this session.
- **MeSH licence:** not verified. NLM generally offers MeSH free of charge, but its terms were not fetched.
- **UMLS Metathesaurus licence:** not verified. In particular, it is unconfirmed whether India-based UMLS users get SNOMED CT content at no cost under India's membership.
