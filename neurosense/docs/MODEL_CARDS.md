# Model cards

Research prototype models. **None of them is a medical device or a diagnostic tool.**
Data background: [DATA_CARD.md](DATA_CARD.md). Licences: [DATA_SOURCES.md](../DATA_SOURCES.md).

## 1. Stroke CT classifier (`brain_scan_res384final`)

| | |
|---|---|
| Task | Label a head CT slice as Hemorrhagic, Ischemic or Normal |
| Model | EfficientNet-B0 (ImageNet weights, fine-tuned), **384x384 input**, dropout 0.35 |
| Training | `python train_scan_ct.py --name res384final --img-size 384 --promote`: 14 epochs (2 with the backbone frozen), weighted cross-entropy, selection by validation macro-F1, about 26 minutes on an RTX 4050 |
| Data | 4,644 training slices from the Kaggle / Teknofest set, group-aware split (see the data card) |
| Preprocessing | Resize the shortest edge to 422, centre crop 422 then 384, ImageNet normalisation, burned-in colour stamp removed. The server runs the same code; on all 993 validation slices its probabilities match the training evaluation to within 0.005 |
| Input gate | `ml/ct_gate.py` rejects colour photos, documents, blank or noise images before classification |
| Decision rule | Calibrated screening rule, below. Fitted on validation by `scripts/calibrate_scan.py`, stored in the meta JSON |

### Why 384 pixels

The first model used 256-pixel input. Ischemic misses were confident and not at unusual slices, which suggested that
downsampling hides subtle changes. Two training runs at each size were compared on **validation only**, with the
calibrated screening rule below:

| Validation | Strokes missed (of 330) | False alarms (of 663) |
|---|---|---|
| 256 px, seed 1 / seed 2 | 23 / 25 | 30 / 29 |
| 384 px, seed 1 / seed 2 | 17 / 20 | 26 / 22 |

Both 384-pixel runs beat both 256-pixel runs on both errors, so 384 was chosen before the test split was used. The final
model was then trained once more and evaluated on test once. Inference takes about 2.3 times the computation (about
150 ms for a heatmap on a laptop CPU).

### Raw model (argmax, before calibration; test split, 994 slices, evaluated once)

| | Recall | n |
|---|---|---|
| Hemorrhagic | 84.5% | 161 |
| Ischemic | 85.8% | 169 |
| Normal | 99.1% | 664 |

Accuracy 94.5%, macro-F1 0.914 (the 256-pixel model: 95.3%, 0.930). Any stroke vs normal: sensitivity 91.5%,
specificity 99.1%; 28 of 330 strokes called Normal.

### Calibrated screening rule (what the app uses)

Three settings, all chosen on the **validation** split and frozen before the test split was read:

1. **Temperature scaling, T = 0.700.** The raw model is under-confident (label smoothing and class weights).
   Calibration error (ECE) on test: 0.071 before, **0.020** after.
2. **Screening threshold.** A slice is called Normal only if the calibrated P(Normal) is at least **0.90**; otherwise it
   is called the likelier stroke type. 0.90 gave the highest stroke sensitivity on validation while keeping specificity
   at or above 95%. Missing a stroke is the costlier error, so this trades false alarms for fewer misses.
3. **Review flag** when the calibrated probability of the result is below **80%** (a policy value, not tuned).

| Stroke vs normal | Sensitivity | Specificity | Strokes missed | False alarms |
|---|---|---|---|---|
| Validation, raw | 90.0% | 99.2% | 33 / 330 | 5 / 663 |
| Validation, calibrated rule | 94.5% | 95.8% | 18 / 330 | 28 / 663 |
| Test, raw | 91.5% | 99.1% | 28 / 330 | 6 / 664 |
| **Test, calibrated rule** | **97.0%** | **94.1%** | **10 / 330** | **39 / 664** |
| External_Test, raw | 87.1% | 95.4% | 9 / 70 | 6 / 130 |
| **External_Test, calibrated rule** | **94.3%** | **90.0%** | **4 / 70** | **13 / 130** |

Test with the calibrated rule: accuracy 92.8%, macro-F1 0.900; recall Hemorrhagic 85.7%, Ischemic 94.1%, Normal 94.1%.
Most remaining hemorrhage errors are called Ischemic (22 of 161), so the stroke is flagged but the type is wrong.
External_Test without near-copies of training images (144): sensitivity 93.5%, specificity 88.8%.

Compared with the 256-pixel model under the same rule: fewer strokes missed on every split (validation 23 to 18, test
11 to 10, External_Test 7 to 4), but more false alarms on test (25 to 39). The validation gain in specificity did not
carry over to test; the gain in sensitivity did.

The review flag marks 5 to 8% of slices; flagged results are wrong about 55 to 60% of the time, unflagged ones about
2.5%. It caught 50 of 72 test errors.

**What calibration cannot fix:** the remaining missed strokes are called Normal with high confidence. The review flag
caught **none** of them (0 of 10 on test, 0 of 4 on External_Test). On validation, 25 ischemic slices were missed by two
independently trained 256-pixel models, so this is systematic, not chance: early ischemic strokes can be invisible on
CT, or the labels may be wrong. The app therefore says on every Normal result that it does not rule out a stroke.

Re-fit after every retraining: `python scripts/calibrate_scan.py --name <run>` (a newly promoted model has no
calibration block, and the server then falls back to plain argmax).

### Heatmaps (Grad-CAM)

For stroke results the scan page shows which parts of the slice raised the score for the predicted type
(`ml/gradcam.py`, `GET /api/scan/{id}/heatmap`). On validation slices checked by eye, hemorrhage maps follow the bright
bleed closely. Ischemic maps are less reliable: some cover the dark (hypodense) territory, others are diffuse or lean
towards the skull edge, and they changed noticeably between the 256- and 384-pixel models. The map is coarse (12x12
cells), explains the model rather than the patient, and is not a lesion outline. No map is made for Normal results,
because it would only show where the model found no evidence.

### Read these before relying on the numbers

- The in-split test scores are **optimistic** (leakage is reduced, not removed, see the data card). The External_Test
  figures are the better guide to unseen data, and even they are from the same source and only 70 strokes.
- The most harmful error is calling a stroke Normal. With the calibrated rule it happened for 3.0% of stroke slices in
  the test split and 5.7% on External_Test, and those misses are confident ones.
- The threshold and temperature were tuned on 993 validation slices (330 strokes); one slice moves sensitivity by 0.3
  points, so treat the second decimal as noise.
- Trained and tested on one dataset. Other scanners, CT windows, MRI and other body parts are out of scope. The input
  gate filters obvious non-CT uploads, not other medical images.
- Not reviewed by a clinician.

## 2. Rehab recommender (`rehab_plan_classifier`, `rehab_difficulty_classifier`)

| | |
|---|---|
| Task | Pick an exercise plan (8 families) and a difficulty (easy, medium, hard) from stroke type, brain region, severity measures and past sessions |
| Models | Random forest (plan), gradient boosting (difficulty), scikit-learn |
| Data | **Synthetic**: 3,750 simulated sessions from 150 simulated patients (`generate_rehab_data.py`) |
| Evaluation | Held-out patients (group split). Plan accuracy 99.3%, difficulty accuracy 99.9%, 5-fold patient-grouped CV on plan 89.9% |

### What these numbers mean

The synthetic data is generated by rules the team wrote (which plan fits which stroke type and region, when difficulty
rises or falls). High accuracy shows the models **learned those rules**. It says nothing about whether the rules suit
real patients. **No real patient data has been used**; the training script will include real logged sessions when they
exist.

A separate, explicit safety rule (`rehab_recommender.apply_frustration`) then lowers difficulty after high strain (>= 55%)
and stops it from rising after moderate strain (>= 30%). It is a rule, not learned.

Exercise plans and their descriptions are the team's design notes and have not been reviewed by a clinician.

## 3. Webcam signals (no training by us)

Hand and pose tracking and the strain estimate use Google MediaPipe models (hand, pose and face landmarker). Strain is
derived from face blendshapes and is a rough estimate of facial effort, not a medical measurement.
