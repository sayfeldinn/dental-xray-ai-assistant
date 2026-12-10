#!/usr/bin/env bash
# Download the public CBCT sample used by the CBCT concept preview and build the viewer assets.
#
#   scripts/cbct_demo/fetch_sample.sh            # downloads to ~/.cache/dentalai, builds frontend/public/cbct-demo/
#
# Sample: 3D Slicer "CBCTDentalSurgery" / PreDentalSurgery.gipl.gz (Slicer sample data,
# github.com/Slicer/SlicerTestingData). Needs: SimpleITK scikit-image scipy numpy pillow.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
CACHE="${CBCT_CACHE:-$HOME/.cache/dentalai}"
SHA=7bfa16945629c319a439f414cfb7edddd2a97ba97753e12eede3b56a0eb09968
FILE="$CACHE/PreDentalSurgery.gipl.gz"
mkdir -p "$CACHE"
if [ ! -f "$FILE" ] || ! echo "$SHA  $FILE" | shasum -a 256 -c --status; then
  curl -fL --retry 3 -o "$FILE" "https://github.com/Slicer/SlicerTestingData/releases/download/SHA256/$SHA"
  echo "$SHA  $FILE" | shasum -a 256 -c
fi
python3 "$ROOT/scripts/cbct_demo/build_assets.py" "$FILE" "$ROOT/frontend/public/cbct-demo"
