#!/usr/bin/env bash
# Download a retraining run (15_retrain_with_clinic_labels) WITHOUT touching
# production weights, and assemble a candidate weights folder for scoring:
# the production tooth/findings/missing-teeth weights plus the new disease model.
# Usage: ./fetch_retrain.sh [staging-dir]
set -euo pipefail

KAGGLE_BIN="${KAGGLE_BIN:-kaggle}"
REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
STAGE="${1:-/tmp/opencode/kaggle_out_retrain}"

mkdir -p "$STAGE/run" "$STAGE/candidate"
echo "==> downloading the retraining run"
"$KAGGLE_BIN" kernels output "${KAGGLE_USER:-sayfeldin}/dentalai-retrain-clinic" -p "$STAGE/run"

cp "$REPO"/ml/weights/*.pt "$STAGE/candidate/"
cp "$STAGE/run/pathology_retrain_best.pt" "$STAGE/candidate/disease_best.pt"
cat "$STAGE/run/retrain_manifest.json"

echo
echo "candidate weights: $STAGE/candidate  (ml/weights is untouched)"
echo "next: score it on both locked sets and run ml/eval/promote.py"
echo "      (docs/ML_MODEL_SWITCH_GUIDE.md, 'Retraining with the dentists' labels')"
