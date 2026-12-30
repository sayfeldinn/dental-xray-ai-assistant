#!/usr/bin/env python3
"""Push the Kaggle training notebooks with the correct dataset attachments.

Kaggle has no internet unless the account is phone-verified, so the notebooks
install ultralytics from the private `dentalai-ml-wheels` dataset (which also
carries the pretrained yolov8s.pt). GPU access also requires phone
verification: https://www.kaggle.com/settings -> Phone Verification.

Usage:
    KAGGLE_BIN=~/.local/bin/kaggle python notebooks/push_kaggle.py [--dry-run]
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
STAGE = Path(os.environ.get("KAGGLE_STAGE", "/tmp/opencode/kaggle_push"))
# The retraining kernel can run under any Kaggle account: KAGGLE_USER=<your username>.
OWNER = os.environ.get("KAGGLE_USER", "sayfeldin")
# Private wheels dataset (ultralytics + yolov8s.pt). Without it the notebook installs from
# PyPI, which needs internet (a phone-verified account). Set KAGGLE_WHEELS="" to skip it.
WHEELS = os.environ.get("KAGGLE_WHEELS", "sayfeldin/dentalai-ml-wheels" if OWNER == "sayfeldin" else "")

NOTEBOOKS = {
    "tooth": {
        "file": "03_train_tooth_detector.ipynb",
        "id": "sayfeldin/dentalai-tooth-detector",
        "title": "DentalAI Tooth Detector",
    },
    "disease": {
        "file": "04_train_disease_detector.ipynb",
        "id": "sayfeldin/dentalai-disease-detector",
        "title": "DentalAI Disease Detector",
    },
    "pathology": {
        "file": "06_train_pathology_v3.ipynb",
        "id": "sayfeldin/dentalai-pathology-v3",
        "title": "DentalAI Pathology v3",
        # needs internet to pull OralXrays-9 from HuggingFace
        "internet": True,
    },
    "findings": {
        "file": "08_train_findings_detector.ipynb",
        "id": "sayfeldin/dentalai-findings-detector",
        "title": "DentalAI Findings Detector",
        "datasets": ["sayfeldin/dentalopg-1550-yolo", "sayfeldin/dentalai-ml-wheels"],
    },
    "pathology_v4": {
        "file": "10_train_pathology_v4.ipynb",
        "id": "sayfeldin/dentalai-pathology-v4",
        "title": "DentalAI Pathology v4",
        # OralXrays comes from HuggingFace at train time
        "internet": True,
        "datasets": [
            "truthisneverlinear/dentex-challenge-2023",
            "sayfeldin/dentalai-ml-wheels",
            "sayfeldin/romania-panoramic-14class",
        ],
        # mount the tooth detector output for the Romanian box conversion
        "kernel_sources": ["sayfeldin/dentalai-tooth-detector"],
    },
    "caries_verifier": {
        "file": "13_train_caries_verifier.ipynb",
        "id": "sayfeldin/dentalai-caries-verifier",
        "title": "DentalAI Caries Verifier",
        # ResNet18 ImageNet weights + Romanian Zenodo fallback need internet
        "internet": True,
        "datasets": [
            "truthisneverlinear/dentex-challenge-2023",
            "sayfeldin/dentalai-ml-wheels",
            "sayfeldin/romania-panoramic-14class",
        ],
        "kernel_sources": ["sayfeldin/dentalai-tooth-detector"],
    },
    "missing_teeth": {
        "file": "14_train_missing_teeth.ipynb",
        "id": "sayfeldin/dentalai-missing-teeth",
        "title": "DentalAI Missing Teeth",
        # ResNet18 ImageNet weights
        "internet": True,
        "datasets": ["truthisneverlinear/dentex-challenge-2023", "sayfeldin/dentalai-ml-wheels"],
        "kernel_sources": ["sayfeldin/dentalai-tooth-detector"],
    },
    "retrain": {
        "file": "15_retrain_with_clinic_labels.ipynb",
        "id": f"{OWNER}/dentalai-retrain-clinic",
        "title": "DentalAI Retrain With Clinic Labels",
        # OralXrays comes from HuggingFace at train time
        "internet": True,
        "datasets": [
            "truthisneverlinear/dentex-challenge-2023",
            *([WHEELS] if WHEELS else []),
            # private; uploaded by notebooks/upload_clinic_export.py
            os.environ.get("KAGGLE_CLINIC_DATASET", f"{OWNER}/dentalai-clinic-labels"),
        ],
    },
}

DATASETS = [
    "truthisneverlinear/dentex-challenge-2023",  # raw DENTEX data
    "sayfeldin/dentalai-ml-wheels",              # ultralytics wheels + yolov8s.pt
]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--only", choices=sorted(NOTEBOOKS), help="push a single kernel")
    args = ap.parse_args()

    for key, spec in NOTEBOOKS.items():
        if args.only and key != args.only:
            continue
        stage = STAGE / key
        stage.mkdir(parents=True, exist_ok=True)
        shutil.copy2(REPO / "notebooks" / spec["file"], stage / spec["file"])
        (stage / "kernel-metadata.json").write_text(json.dumps({
            "id": spec["id"],
            "title": spec["title"],
            "code_file": spec["file"],
            "language": "python",
            "kernel_type": "notebook",
            "is_private": True,
            "enable_gpu": True,
            "enable_internet": spec.get("internet", False),
            "dataset_sources": spec.get("datasets", DATASETS),
            "competition_sources": [],
            "kernel_sources": spec.get("kernel_sources", []),
            "model_sources": [],
        }, indent=2))

        cmd = [KAGGLE, "kernels", "push", "-p", str(stage)]
        print("+", " ".join(cmd))
        if not args.dry_run:
            subprocess.run(cmd, check=True)

    print("\nRun status:  kaggle kernels status <id>")
    print("Logs:        kaggle kernels output <id> -p <dir>")
    print("Weights:     ./fetch_weights.sh")


if __name__ == "__main__":
    sys.exit(main())
