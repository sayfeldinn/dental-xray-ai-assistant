#!/usr/bin/env python3
"""Upload the newest clinic training export to a PRIVATE Kaggle dataset.

The retraining notebook (15_retrain_with_clinic_labels.ipynb) attaches it. The
upload holds one export folder from backend/scripts/export_training_set.py plus
ml/training/clinic_mix.py, which the notebook imports.

These are patient radiographs, de-identified and consented for training. Before
the first upload, make sure the clinic's data-sharing agreement names Kaggle
(Google) as a processor: docs/TRAINING_DATA_CONSENT.md, part C.

Usage:
    python notebooks/upload_clinic_export.py training-exports/<snapshot> [--dry-run]
    KAGGLE_USER=<your Kaggle username>  (dataset <user>/dentalai-clinic-labels)
"""

import argparse
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
KAGGLE = os.environ.get("KAGGLE_BIN", "kaggle")
OWNER = os.environ.get("KAGGLE_USER", "sayfeldin")
DATASET = os.environ.get("KAGGLE_CLINIC_DATASET", f"{OWNER}/dentalai-clinic-labels")
STAGE = Path(os.environ.get("KAGGLE_STAGE", "/tmp/opencode/kaggle_clinic"))


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("export", type=Path, help="training-exports/<snapshot> folder")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    manifest = args.export / "manifest.json"
    if not manifest.exists() or not (args.export / "test_ground_truth.json").exists():
        sys.exit(f"{args.export} is not a complete export (manifest.json, test_ground_truth.json)")
    snapshot = json.loads(manifest.read_text())["snapshot"]

    if STAGE.exists():
        shutil.rmtree(STAGE)
    STAGE.mkdir(parents=True)
    # The locked test images travel too (scoring needs them) but clinic_mix never stages them.
    shutil.copytree(args.export, STAGE / snapshot)
    shutil.copy2(REPO / "ml" / "training" / "clinic_mix.py", STAGE / "clinic_mix.py")
    (STAGE / "dataset-metadata.json").write_text(
        json.dumps(
            {
                "id": DATASET,
                "title": "DentalAI clinic labels",
                "licenses": [{"name": "other"}],
                "isPrivate": True,
            },
            indent=2,
        )
    )

    exists = not args.dry_run and (
        subprocess.run([KAGGLE, "datasets", "status", DATASET], capture_output=True).returncode == 0
    )
    cmd = (
        [KAGGLE, "datasets", "version", "-p", str(STAGE), "-m", f"snapshot {snapshot}", "-r", "zip"]
        if exists
        else [KAGGLE, "datasets", "create", "-p", str(STAGE), "-r", "zip"]  # private by default
    )
    print("+", " ".join(cmd))
    if not args.dry_run:
        subprocess.run(cmd, check=True)
    print(f"\n{DATASET} -> snapshot {snapshot}. Next: python notebooks/push_kaggle.py --only retrain")


if __name__ == "__main__":
    main()
