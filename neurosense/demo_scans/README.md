# Demo scans

Head CT slices to upload on the Scan page during a demo. Picked from the **test split** of the Kaggle
[brain-stroke-ct-dataset](https://www.kaggle.com/datasets/ozguraslank/brain-stroke-ct-dataset), so the model never
trained on them, and checked with the live model (384 px, calibrated screening rule).

| File | Expected result |
|---|---|
| `hemorrhagic_1.png` … `_3.png` | Hemorrhagic stroke, chance of stroke above 99%, heatmap on the bleed |
| `ischemic_1.png` … `_3.png` | Ischemic stroke, chance of stroke above 99% |
| `normal_1.png` … `_3.png` | Normal, with the note that Normal never rules out a stroke |
| `needs_review_example.png` | A hemorrhagic slice the model is less sure of: shown with "Needs clinician review" |
| `not_a_ct_photo.jpg` | A colour photo of a hand: rejected by the input check before classification |

The images are **not in git**: the dataset's licence is unverified (see `DATA_SOURCES.md`), so they stay on this
machine. To recreate them, download the dataset (`python scripts/download_dataset.py`) and copy slices from the test
split listed in `data/processed/stroke_ct/manifest.csv`.

Research prototype: these results are not diagnoses.
