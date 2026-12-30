# ML Model Guide: ml/ (v3)

> **Current models as of 2026-11-03.** The disease detector is v3, trained on
> 9,848 unique panoramas (DENTEX + OralXrays). v2 training logs and report are
> in `docs/evidence/mlv2/`; the v1 coordinator + random-forest pipeline is
> recoverable from tag `ml-v1-baseline` (its local `archive/` copy was removed in
> the 2026-11 cleanup). A Romanian-augmented v4 was trained
> and rejected on 2026-11-04 (it lost Caries, tooth and joint accuracy on the
> locked 50); see "Candidate v4" below. `notebooks/README.md` covers training
> and `ml/eval/evaluation_report_v3.md` has the full benchmark.
>
> **Numbers in this guide are the reproducible harness run.** The conference
> headline table (overall P 82.6 / R 79.7 / F1 81.1) comes from a separate
> presenter run whose evidence is still pending; see `submission/FACTS.md` §4 and
> `submission/CONFERENCE_CHECKLIST.md`. Do not blend the two.

## Overview

The shipped pipeline is two clinical YOLO detectors joined by geometric
association, plus an advisory findings model:

```
panorama
  ├─ tooth detector   (32 classes, one per FDI tooth)   -> tooth boxes + numbers
  ├─ disease detector (4 classes)                        -> lesion boxes + labels
  │           └─ association: IoU -> containment -> nearest centre
  └─ findings detector (11 classes, advisory)            -> /predict + /findings
```

Both models are `yolov8s`, trained at 1024 px. The tooth detector labels every
tooth directly, which is what removed the old coordinator + random forest: v1
detected four quadrant boxes and then *guessed* the tooth number from lesion
geometry.

The tooth detector is unchanged from v2 (540 training panoramas). The disease
detector is v3: the same `yolov8s` / 1024 px recipe as v2, retrained on 9,848
unique images with 4 classes (caries, deep caries, periapical, impacted).

## What changed from v1

| | v1 | v2 |
|---|---|---|
| Tooth identification | quadrant coordinator + random forest | 32-class detector |
| Disease detector input | cropped quadrants | full panorama |
| Inference resolution | 416 px | 1024 px |
| Class imbalance | unhandled (13.9:1) | image oversampling (7.0:1) |
| Models in `production/` | 3 (`.pt` + `.joblib`) | 2 (`.pt`) |
| Training notebooks | ad hoc, validated on training data | reproducible 00-05 with a locked split |

## Model files

| File | Size | Purpose |
|---|---|---|
| `production/tooth_best.pt` | ~22 MB | 32 FDI classes, `imgsz=1024`, `conf=0.25` |
| `production/disease_best.pt` | ~22 MB | 4 disease classes, `imgsz=1024`, `conf=0.20` |
| `production/findings_best.pt` | ~22 MB | 11 advisory findings classes, `imgsz=640`, `conf=0.40` |
| `production/pipeline_config.json` | small | class maps, thresholds, training provenance |

Weights are **not committed** (gitignored). The shipped set is published as the
`weights-v3` GitHub Release; install and checksum-verify it with:

```bash
./notebooks/fetch_release_weights.sh            # needs `gh auth login`
```

`production/weights.sha256` pins the exact files scored on the locked 50.

> **macOS:** Safari unzips `.pt` files on download (a `.pt` is a zip archive), leaving
> a folder with `data.pkl` inside instead of the file. Use the script above, or
> turn off Safari's "Open safe files after downloading".

To pull the raw training runs from Kaggle instead:

```bash
KAGGLE_BIN=~/.local/bin/kaggle ./notebooks/fetch_weights.sh
KAGGLE_BIN=~/.local/bin/kaggle ./notebooks/fetch_findings.sh   # advisory model
```

`inference_pipeline.py` loads each model lazily on first use, so the API starts
even if one weight file is missing; the error then surfaces on `/predict`.

## Configuration

### Backend environment variables (`backend/.env`)

```env
ML_API_URL=http://localhost:8001
ML_TIMEOUT_SECONDS=60
ML_ALLOW_MOCK_FALLBACK=true
ML_DEFAULT_CONFIDENCE=0.2
```

### Port

The ML service runs on **8001** so it does not collide with the backend:

```bash
cd ml/service
uvicorn app:app --host 0.0.0.0 --port 8001 --reload
```

## API endpoints

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/` | health check (`models_loaded`) |
| `POST` | `/predict` | multipart image -> detections + quadrant boxes + report |
| `POST` | `/findings` | advisory findings: missing teeth, BDR, fillings, crowns, ... |

`/predict` takes an optional `?confidence_threshold=0.20` query parameter
(`0.0`–`1.0`). Detections are filtered after tooth association; the value is
echoed back as `confidence_threshold`. The backend and the UI pass it through
(upload form and the re-analyze control).

`/predict` returns the v1-compatible contract, so the backend needs no changes:

```json
{
  "image_width": 2872,
  "image_height": 1504,
  "confidence_threshold": 0.2,
  "quadrants": [{"quadrant": 1, "confidence": 0.93, "box": [x1, y1, x2, y2]}],
  "detections": [{
    "quadrant": 4, "tooth_id": 7, "tooth": "Tooth_7", "tooth_fdi": "47",
    "tooth_confidence": 0.88,
    "disease": "Caries", "disease_id": 1, "disease_confidence": 0.94,
    "association_confidence": 0.83,
    "box": [x1, y1, x2, y2]
  }],
  "num_detections": 8,
  "missing_teeth": [{"quadrant": 1, "tooth_id": 6, "tooth": "Tooth_6",
                     "tooth_fdi": "16", "confidence": 0.71,
                     "bounded_by": ["15", "17"], "gap_probability": 0.93,
                     "box": [x1, y1, x2, y2]}],
  "missing_teeth_advisory": true,
  "model": {"tooth": "tooth_best.pt", "disease": "disease_best.pt",
            "missing_teeth": "missing_teeth.pt",
            "missing_teeth_gap_threshold": 0.4,
            "architecture": "tooth_detector+disease_detector",
            "pipeline_version": "v3",
            "findings": "findings_best.pt"},
  "findings": [{
    "finding_id": 6, "finding": "Missing Teeth", "confidence": 0.72,
    "box": [x1, y1, x2, y2]
  }],
  "findings_advisory": true,
  "ai_generated_report": "..."
}
```

`quadrants` is now **derived** from the tooth boxes (union per FDI quadrant)
rather than produced by a coordinator model.

`missing_teeth` entries carry the interpolated gap `box` so the UI can draw them;
`confidence` is the weaker of the two bracketing teeth, `gap_probability` is the
classifier score when the model is present.

`model` is provenance for the run: it names every weight file, the missing-teeth
gate and the pipeline version (`pipeline_version` in `pipeline_config.json`), so
a stored `raw_ml_output` is reproducible.

`findings` is the advisory DentalOPG layer (see below); it never feeds the
clinical report. Set `"findings_in_predict": false` in `pipeline_config.json`
to omit it from `/predict`.

## Setup and testing

```bash
# 1. weights
ls -lh ml/weights/*.pt      # tooth, disease, findings

# 2. dependencies
cd ml/service
pip install -r requirements.txt

# 3. verify everything
cd ..
python verify_setup.py

# 4. start
cd api && uvicorn app:app --host 0.0.0.0 --port 8001 --reload

# 5. smoke test
curl -X POST http://localhost:8001/predict -F "file=@/path/to/panorama.png"
```

## Disease mapping

| id | name |
|---|---|
| 0 | Impacted |
| 1 | Caries |
| 2 | Periapical Lesion |
| 3 | Deep Caries |

This is identical to the DENTEX `category_id_3` order and to
`pipeline_config.json`, so no remapping is needed anywhere in the stack.

## Findings layer (advisory)

`production/findings_best.pt` is a separate 11-class detector for what the
DENTEX taxonomy does not cover: missing teeth, BDR, fillings, crowns, root
canals, bridges, impacted/unerupted teeth, periapical abscess and
periodontitis. It is appended to `/predict` as an advisory `findings` list
(and is also available on its own `POST /findings` endpoint), but it never
feeds the clinical report.

| Split | Images | mAP@0.5 | mAP@0.5:0.95 |
|---|---|---|---|
| DentalOPG val | 303 | 61.9% | 25.1% |
| DentalOPG test (held out) | 154 | 59.4% | 24.9% |

Per-class test AP@0.5: Bridge 99.5%, Cap 94.7%, Unerupted Wisdom 78.3%,
Horizontal Impaction 67.6%, Missing Teeth 65.4%, Periodontitis 55.5%,
BDR 53.8%, Filling 50.9%, Apical Abscess 31.3%, Root Canal 28.1%,
Distoangular Impaction 28.0%.

The model is trained in `notebooks/08_train_findings_detector.ipynb` on
DentalOPG 1550 (1,068 train / 303 val / 154 test, 640 px). Caries is excluded
because the DENTEX detector already owns it, and "Normal Teeth" is excluded
because its 5,076 boxes would teach the model to box every tooth.

**Domain caveat.** DentalOPG is a different hospital population at 640×640.
On the locked DENTEX 50 the model produces tooth-sized, anatomically plausible
boxes, but there is no DENTEX ground truth for these findings, so accuracy
there is unknown. A cross-hospital check on the Romanian external split
(Zenodo 15487430, 176 images), mapping each Romanian class to its nearest
DentalOPG equivalent, scored mAP@0.5 11.8% (horizontal impaction 31.7%, root
canal 23.1%, filling 9.9%, cap 6.0%, periodontitis and apical abscess 0). The Romanian restoration and
endodontic boxes are lesion-level while DentalOPG's are tooth-level, so this
is a lower bound rather than a like-for-like score; it nonetheless shows the
model does not transfer to a new hospital without re-annotation. That is why
the response carries `"advisory": true`, why it is not merged into the
diagnosis path, and why it must not be presented as a diagnosis until it is
validated on an external labelled set with matching box definitions.

## Tooth numbering

The tooth detector's class index maps to FDI as:

```python
quadrant = index // 8 + 1     # 1-4
tooth    = index % 8 + 1      # 1-8
fdi      = f"{quadrant}{tooth}"
```

Class 0 = FDI 11 (upper-right central incisor) ... class 31 = FDI 48
(lower-right third molar).

**Do not flip images** when training or augmenting the tooth detector: FDI
labels are position-dependent, so a mirrored panorama would swap quadrants
while the label stays the same. The training notebook disables `fliplr`,
`flipud` and `mosaic` for exactly this reason.

## Performance

Locked official DENTEX validation set (50 panoramas / 182 lesions), scored with
`ml/eval/evaluate.py`:

| Metric | v1 | v2 | v3 |
|---|---|---|---|
| mAP@0.5 | 45.3% | 50.1% | **61.1%** |
| mAP@0.5:0.95 | 28.0% | 32.4% | **38.7%** |
| Precision | 40.9% | 43.0% | **44.6%** |
| Recall | 56.6% | 64.3% | **74.2%** |
| Disease accuracy | 83.6% | 87.7% | **89.0%** |
| Tooth accuracy | 75.9% | 91.5% | **91.7%** |
| Quadrant accuracy | 99.1% | 100.0% | **100.0%** |
| Joint accuracy | 66.4% | 80.0% | **82.8%** |

Both v2 and v3 are scored with class-agnostic tooth-box dedup at IoU 0.6
(`tooth_nms_iou`). Without it, YOLO's per-class NMS keeps two class hypotheses
for the same tooth and v2 scores 89.2% tooth / 78.5% joint.

AP figures were re-scored on 2026-12-20. Until then the harness divided recall by
the matched detections instead of all lesions, so "AP" was the class precision
(v1/v2/v3 mAP@0.5 used to read 49.8 / 51.7 / 54.2). Precision, recall and the
accuracies above were never affected.

Per-class AP@0.5 (v3): Impacted 86.2%, Caries 46.9%, Periapical Lesion 55.6%,
Deep Caries 55.9%. Against v2, Impacted (+13.5 pp) and Caries (+15.5 pp)
improve significantly and Deep Caries rises 38.4% -> 55.9%; Periapical is flat
(58.1% -> 55.6%, only 9 lesions). At the 0.20 operating point Deep Caries
*precision* fell 59.3% -> 51.1% because OralXrays labels deep lesions simply as
caries, so the model often prefers the broader label. Caries remains the weakest
clinically important class.

### How much of this is noise?

`ml/eval/significance.py` re-analyses the same two prediction files
with paired statistics (McNemar exact test per lesion, plus a bootstrap that
resamples the 50 panoramas). Results in
`ml/eval/paired_significance.md`. Summary:

| metric | delta | 95% CI | verdict |
|---|---|---|---|
| tooth (end-to-end) | +17.0 pp | [+7.0, +28.3] | **significant** (McNemar p=0.0002) |
| joint (end-to-end) | +14.8 pp | [+5.4, +24.7] | **significant** (p=0.0009) |
| recall | +7.7 pp | [+0.0, +15.4] | borderline |
| mAP@0.5 | +4.8 pp | [-3.9, +14.5] | **not significant** |
| Caries AP@0.5 | +9.1 pp | [+1.0, +16.9] | significant |
| Periapical AP@0.5 | +24.7 pp | [+0.0, +64.6] | large but underpowered (n=9) |

#### v2 vs v3

`ml/eval/paired_significance_v2_v3.md`:

| metric | delta | 95% CI | verdict |
|---|---|---|---|
| recall | +9.9 pp | [+4.5, +15.8] | **significant** (McNemar p=0.003) |
| tooth (end-to-end) | +7.7 pp | [+2.7, +13.0] | **significant** (p=0.009) |
| joint (end-to-end) | +8.8 pp | [+2.8, +14.9] | **significant** (p=0.007) |
| mAP@0.5 | +11.0 pp | [+3.2, +19.2] | **significant** |
| Impacted AP@0.5 | +13.5 pp | [+3.5, +24.9] | **significant** |
| Caries AP@0.5 | +15.5 pp | [+7.6, +23.1] | **significant** |
| Periapical AP@0.5 | -2.5 pp | [-23.8, +15.6] | underpowered (n=9) |
| Deep Caries AP@0.5 | +17.5 pp | [-1.3, +34.8] | suggestive, not significant |

The defensible claim for v2 was: **v2 identifies teeth substantially better and
is not worse at lesion detection.** v3 adds significant gains on top: mAP@0.5
+11.0 pp, Caries AP +15.5 pp and recall +9.9 pp (McNemar p=0.003). Conditioned on detected
lesions, tooth accuracy is essentially tied (91.7% vs 91.5%); v3's end-to-end
tooth gain (+7.7 pp) comes from detecting more lesions, not from better tooth
assignment. The end-to-end rates over all 182 ground-truth lesions are
73.1% / 65.9%, which is the more clinically meaningful number.

### Candidate v4 (rejected, 2026-11-04)

v4 added the Romanian 14-class dataset (Zenodo 15487430) to v3's training mix.
Romanian caries/apical labels are tight lesion boxes, so each was converted to
its smallest containing tooth box with the production tooth detector (99%
containment; converted median area 1.18% vs 1.21% in DENTEX). 1,304 images /
3,738 converted boxes were added, and the DENTEX val split was unchanged.

Validation (107 DENTEX images) improved: mAP@0.5 62.5% -> 65.7%,
mAP@0.5:0.95 41.9% -> 43.4%, Periapical 41.6% -> 51.8%, Caries 52.0% -> 51.7%.
The locked 50 did not:

| Metric | v3 | v4 | Δ |
|---|---|---|---|
| mAP@0.5 | 61.1% | 60.7% | -0.5 |
| mAP@0.5:0.95 | 38.7% | 42.3% | +3.6 |
| Precision | 44.6% | 45.0% | +0.4 |
| Recall | 74.2% | 71.4% | -2.8 |
| Disease accuracy | 89.0% | 86.4% | -2.6 |
| Tooth accuracy | 91.7% | 91.4% | -0.3 |
| Joint accuracy | 82.8% | 78.6% | -4.2 |
| Caries AP@0.5 | 46.9% | 40.6% | -6.3 |
| Periapical AP@0.5 | 55.6% | 61.6% | +6.1 |
| Deep Caries AP@0.5 | 55.9% | 58.2% | +2.3 |

(AP re-scored 2026-12-20; see "Performance".) Paired bootstrap: joint -5.5 pp
[-11.3, +0.6], P(v4 > v3) = 0.029; Caries AP -6.3 pp [-14.4, +1.7],
P(v4 > v3) = 0.058; per-lesion McNemar joint p = 0.076. v4 improved localisation
(mAP@0.5:0.95) but became more conservative (recall -2.8 pp), which costs
clinically meaningful joint accuracy. It fails the promotion rule (lower
mAP@0.5, Caries AP down more than 3 points), so v3 stays.

The weights are kept out of `production/`; the run is reproducible with
`notebooks/10_train_pathology_v4.ipynb` and `11_evaluate_v4.ipynb`. This is a
real domain trade-off, not a bug: the same conversion that makes Romanian
boxes DENTEX-shaped also teaches the model a slightly different box scale and
a more conservative confidence profile.

`notebooks/12_cross_hospital.ipynb` adds the external check. On the Romanian
external split (a hospital neither model trained on), the shipped v3 disease
detector scores mAP@0.5 43.3% with tooth-converted GT (Impacted 77.7%,
Periapical 34.6%, Caries 17.7%), and the findings model 11.8% with
class-mapped GT. Neither model transfers to a new hospital without local
re-annotation, which is why the findings layer remains advisory.

### Caries verifier (optional, not promoted, 2026-11-04)

Caries is localised well by v3 (96% of the locked-50 caries are hit at IoU 0.5)
but ranked poorly (35% precision). A binary ResNet18 was trained on
**tooth crops** to score each caries detection: positives are teeth containing
caries/deep caries; negatives are healthy teeth plus Romanian restoration teeth
(`OBT`/`END`/`PRR`) as hard negatives. Held-out DENTEX val AUC 0.843
(`notebooks/13_train_caries_verifier.ipynb`).

It is used as a **gate**: Caries / Deep Caries detections whose crop score is
below a threshold are dropped. The threshold (0.9) was chosen on the held-out
107-image DENTEX split, never on the locked 50.

> **Re-score needed.** The AP rows of this table (and the paired AP result below)
> were computed with the defective AP, which returned class precision: note that
> "Caries AP" equals "Caries precision". The threshold was also picked by
> maximising that figure on the held-out split. Precision, recall and accuracy
> rows are valid. Re-run `ml/research/rerank_caries.py` with the corrected harness
> before drawing conclusions about AP.

| Metric | v3 | gate 0.7 | gate 0.9 |
|---|---|---|---|
| mAP@0.5 | 54.2% | 56.8% | **59.6%** |
| mAP@0.5:0.95 | 38.2% | 40.1% | **42.8%** |
| Precision | 44.6% | – | **54.7%** |
| Recall | 74.2% | 72.5% | 70.3% |
| Caries AP@0.5 | 35.3% | 39.1% | **46.2%** |
| Caries precision | 35.3% | 39.1% | **46.2%** |
| Caries recall | 70.3% | 67.3% | 65.3% |
| Deep Caries AP@0.5 | 51.1% | 57.5% | **61.8%** |
| Disease accuracy | 89.0% | 90.6% | **91.1%** |
| Tooth accuracy | **91.7%** | 91.4% | 91.1% |
| Joint accuracy | 82.8% | 84.2% | **84.4%** |

Paired over the 50 images, mAP (+5.4 pp [+3.1, +8.4]) and Caries AP
(+10.8 pp [+6.7, +15.3]) improve **significantly**, but recall (−3.8 pp) and
end-to-end tooth (−5.5 pp) and joint (−3.3 pp) drop **significantly**. The gate
trades recall for precision; it raises AP, which rewards a clean top of the
ranking, but removes real detections.

Per the promotion rule it does not ship: it does not beat v3 on tooth accuracy
(91.1% vs 91.7%, conditioned on matched lesions) and the more clinically
meaningful end-to-end joint falls. The code is wired but **off by default**
(`caries_verifier.enabled = false` in `pipeline_config.json`). To try it::

    ./notebooks/fetch_caries_verifier.sh
    DENTEX_CARIES_VERIFIER=/tmp/opencode/kaggle_out_verifier/caries_verifier.pt:gate:0.7 \
      python ml/eval/evaluate.py --local --images-dir ... --gt ...

`mode: "scale"` (confidence `*= p^alpha`) is also supported but does not change
AP, because it preserves the confidence ordering.

### Missing teeth (derived + classifier, advisory, 2026-11-05)

DENTEX enumerates every visible tooth as (quadrant, tooth 1-8), so a missing
tooth can be derived: an FDI slot is empty while detected teeth exist on both
sides of it in the same quadrant — an interior gap, i.e. a real edentulous
space. Third molars and arch edges are excluded (ambiguous with agenesis and
cropping).

The plain rule scores **F1 0.733** (P 0.733 / R 0.733) on the tooth detector's
held-out 94-image split. A **ResNet18 gap-vs-tooth classifier** then validates
each candidate gap crop, lifting it to **F1 0.796** (P 0.896 / R 0.717) on the
same split; a split-half check that selects the threshold on one half and
scores the other gives **F1 ~0.80**, so the gain is not threshold-tuning. The
classifier's own validation AUC is 0.93.

- Train: `notebooks/14_train_missing_teeth.ipynb` (detector-localized interior
  slot crops FDI 2-7, labeled by enumeration GT; 540/94 split).
- Eval: `ml/research/missing_teeth_model_eval.py` (rule vs classifier).
- Config: `missing_teeth_model`, `missing_teeth_conf = 0.30`,
  `missing_teeth_gap_threshold = 0.40`. Without the model the pipeline falls
  back to the plain rule.
- Weights are gitignored; fetch with `notebooks/fetch_missing_teeth.sh`.

`/predict` returns it as `missing_teeth` (FDI, bounding teeth, and
`gap_probability` from the classifier) with `missing_teeth_advisory: true`. It
inherits the tooth detector's presence errors and excludes third molars and
edge teeth, so it is advisory.

The official locked 50 cannot supply missing-teeth ground truth: its
`validation_triple.json` annotates only the 182 diseased teeth, not the full
enumeration.

### Inference time

Measured on CPU (16-core) with `imgsz=1024`: ~0.25 s per image per model,
~0.5 s for the full pipeline. On a T4 the detectors run at ~15 ms each.

## Troubleshooting

### "Models not loaded"

`models_loaded` is set at import time. If it is `False`, the module itself
failed to import — usually a missing `ultralytics`. Check:

```bash
python -c "import ultralytics; print(ultralytics.__version__)"
```

Missing weights do **not** set `models_loaded=False` (loading is lazy); they
raise on the first `/predict` instead.

### "No module named 'ultralytics'"

```bash
pip install -r ml/service/requirements.txt
```

### Port already in use

```bash
lsof -i :8001
```

### Slow inference

Check the device actually used:

```python
import torch; print(torch.cuda.is_available())
```

CPU inference is ~0.5 s per panorama, which is fine for the review UI but not
for batch processing.

### Path errors

All model paths in `pipeline_config.json` must stay **relative**
(`tooth_best.pt`, not `D:/.../tooth_best.pt`); `inference_pipeline.py` joins
them with its own directory.

## Retraining

See `notebooks/README.md`. Short version:

1. `02_prepare_dataset.ipynb` rebuilds the DENTEX split locally (seed 42).
2. `03` / `04` train the tooth and DENTEX-only disease detectors on Kaggle.
3. `06_train_pathology_v3.ipynb` adds OralXrays and trains the v3 disease
   detector; `./notebooks/fetch_v3.sh` pulls the run without touching
   `production/`.
4. `07_evaluate_v3.ipynb` scores a candidate on the locked 50, writes
   `evaluation_report_v3.md`, and runs the paired significance test.

Promotion rule (2026-12-20, `pipeline_config.json` → `evaluation.promotion`): a
candidate ships only if, on **every** locked test set — the DENTEX locked-50 and
the clinic's own locked split from `backend/scripts/export_training_set.py` —
mAP@0.5 is not lower than the incumbent's and no class loses more than 3 AP@0.5
points; then a dentist reviews it and signs off. `ml/eval/promote.py` applies
the rule.

### Retraining with the dentists' labels

Every scan a dentist marks *review complete* becomes training data, once that
dentist has accepted the terms of use (asked on first sign-in). The loop, end to end:

0. **Check progress**: the app's *Training data* page, shown to developers only
   (`python -m scripts.set_developer --email ...`), counts what an export would
   write, using the same rules, and why reviews are held back.
1. **Export** (backend machine, needs the service-role key):
   `cd backend && python -m scripts.export_training_set` shows what is ready;
   `--apply` writes `training-exports/<snapshot>/` with YOLO `train`/`val`/`test`,
   `test_ground_truth.json` (the clinic's locked test set in DENTEX format) and
   `manifest.json`. Look through the images for burned-in names first.
2. **Upload** the newest snapshot as a private Kaggle dataset:
   `python notebooks/upload_clinic_export.py training-exports/<snapshot>`.
   It bundles `ml/training/clinic_mix.py`. Check the data-sharing agreement
   names Kaggle first (`docs/TRAINING_DATA_CONSENT.md`).
3. **Train**, either way:
   - **Full retrain on Kaggle** (free GPU): `python notebooks/push_kaggle.py --only retrain`
     runs `15_retrain_with_clinic_labels.ipynb`: the v3 recipe plus the clinic's
     train images (oversampled) and val images. The clinic test split is never
     staged. Any Kaggle account works: create one, phone-verify it (Settings →
     Phone verification; needed for GPU and internet), put the API token in
     `~/.kaggle/kaggle.json`, `pip install kaggle`, and prefix steps 2-4 with
     `KAGGLE_USER=<your username>`. Without the private wheels dataset the notebook
     installs ultralytics from PyPI. Colab or a rented GPU can run the same notebook.
   - **Fine-tune on a laptop** (Apple Silicon or CPU), no Kaggle needed:

     ```bash
     uv venv ml/.venv-train --python 3.12
     uv pip install --python ml/.venv-train/bin/python -r ml/training/requirements-mac.txt
     ml/.venv-train/bin/python ml/training/fetch_dentex_replay.py --count 300   # once, ~200 MB
     ml/.venv-train/bin/python ml/training/finetune_local.py --smoke            # can this machine train?
     ml/.venv-train/bin/python ml/training/finetune_local.py --export training-exports/<snapshot> --name clinic-1
     ```

     It starts from the production disease model and trains on the clinic scans
     plus DENTEX "replay" images, so it does not forget the public data. It writes
     `ml/training/runs/<name>/candidate/` (production weights + the new disease
     model), which replaces step 4's download. Cheaper than a full retrain, and
     judged by exactly the same promotion rule.
4. **Fetch** (Kaggle only): `./notebooks/fetch_retrain.sh` downloads the run and builds a
   candidate weights folder (production weights + the new `disease_best.pt`).
   `ml/weights/` is not touched.
5. **Score** incumbent and candidate on both locked sets (one `--out-dir` each):

   ```bash
   C=/tmp/opencode/kaggle_out_retrain/candidate
   E=training-exports/<snapshot>
   python ml/eval/evaluate.py --local --images-dir <dentex>/xrays --gt validation_triple.json --out-dir runs/v3/locked50
   DENTEX_MODEL_DIR=$C python ml/eval/evaluate.py --local --images-dir <dentex>/xrays --gt validation_triple.json --out-dir runs/cand/locked50
   python ml/eval/evaluate.py --local --images-dir $E/images/test --gt $E/test_ground_truth.json --out-dir runs/v3/clinic
   DENTEX_MODEL_DIR=$C python ml/eval/evaluate.py --local --images-dir $E/images/test --gt $E/test_ground_truth.json --out-dir runs/cand/clinic
   ```

6. **Decide**:

   ```bash
   python ml/eval/promote.py --incumbent v3 --candidate v5 \
     --set dentex_locked50 runs/v3/locked50/evaluation_results.json runs/cand/locked50/evaluation_results.json \
     --set clinic_locked runs/v3/clinic/evaluation_results.json runs/cand/clinic/evaluation_results.json \
     --record ml/eval/promotion_v5.json
   ```

   Until the clinic has a test set, the clinic set can only be left out with
   `--skip clinic_locked --reason "..."`, which is written into the record. A test
   set with under 50 lesions is flagged as noisy.
7. **Sign off**: a dentist reviews the candidate's predictions on the clinic test
   images, then `python ml/eval/promote.py --sign-off ml/eval/promotion_v5.json
   --dentist "Dr ..."`.
8. **Ship**: publish the weights as a new GitHub Release (as `weights-v3` was),
   update `pipeline_version` and `weights.sha256`, and commit the record and the
   evaluation reports with it.
