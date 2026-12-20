"""
Export completed reviews as a frozen, de-identified YOLO dataset for retraining the disease model.

    cd backend && python -m scripts.export_training_set                 # dry run: what would be exported
    cd backend && python -m scripts.export_training_set --apply         # write ../training-exports/<snapshot>/

Only scans whose review is complete AND whose patient consented to training use are exported, always
with their latest label set. Patients are assigned to train / val / test by a fixed rule
(app/services/labels/yolo.py): the test patients are the locked test set, never train on them.

Names, ids and image metadata are removed. Text burned INTO the pixels is not: look through the
images before sharing an export. Needs Pillow (pip install pillow).
"""

import argparse
import hashlib
import io
import json
import sys
from collections import Counter
from collections.abc import Callable, Iterable
from pathlib import Path
from typing import Any
from uuid import UUID

from app.services.labels import CLASS_NAMES, dentex_ground_truth, split_of, yolo_lines

DEFAULT_OUT = Path(__file__).resolve().parents[2] / "training-exports"
PAGE = 500


def pseudonym(value: Any) -> str:
    return hashlib.sha256(str(value).encode()).hexdigest()[:16]


def select(rows: Iterable[dict]) -> tuple[list[dict], Counter]:
    """The latest label set of every usable scan, and why the others were left out."""
    latest: dict[str, dict] = {}
    for row in rows:
        known = latest.get(row["scan_id"])
        if known is None or row["version"] > known["version"]:
            latest[row["scan_id"]] = row
    usable, skipped = [], Counter()
    for row in latest.values():
        scan = row["scans"]
        if not scan["patients"]["training_consent"]:
            skipped["no consent to training use"] += 1
        elif scan["status"] != "reviewed":
            skipped["changed since the review was completed"] += 1
        elif row["modality"] != "panoramic":
            skipped["not a panoramic"] += 1
        elif row["unlocated_missed"]:
            skipped["missed finding without a box"] += 1
        elif not (row["storage_path"] and row["image_width"] and row["image_height"]):
            skipped["no stored image or size"] += 1
        else:
            usable.append(row)
    return sorted(usable, key=lambda r: r["scan_id"]), skipped


def snapshot_id(rows: list[dict]) -> str:
    """Same label sets, same id: a model can be traced back to exactly what it was trained on."""
    return pseudonym("|".join(f"{r['scan_id']}:{r['version']}" for r in rows))


def strip_metadata(data: bytes, width: int, height: int) -> bytes:
    """Re-encode the pixels alone, dropping EXIF and other embedded metadata."""
    from PIL import Image

    with Image.open(io.BytesIO(data)) as image:
        if image.size != (width, height):
            raise ValueError(f"image is {image.size}, labels are for {(width, height)}")
        mode = "L" if image.mode == "L" else "RGB"
        pixels = image.convert(mode)
        clean = Image.frombytes(mode, pixels.size, pixels.tobytes())
    out = io.BytesIO()
    clean.save(out, format="PNG")
    return out.getvalue()


def write(rows: list[dict], out: Path, download: Callable[[str], bytes]) -> dict:
    out.mkdir(parents=True)  # refuses to overwrite an earlier snapshot
    images, test_set = [], []
    for row in rows:
        patient_id = UUID(row["scans"]["patient_id"])
        split, name = split_of(patient_id), pseudonym(row["scan_id"])
        width, height = row["image_width"], row["image_height"]
        for kind in ("images", "labels"):
            (out / kind / split).mkdir(parents=True, exist_ok=True)
        (out / "images" / split / f"{name}.png").write_bytes(
            strip_metadata(download(row["storage_path"]), width, height)
        )
        if split == "test":
            test_set.append((f"{name}.png", width, height, row["labels"]))
        lines = yolo_lines(row["labels"], width, height)
        (out / "labels" / split / f"{name}.txt").write_text("".join(f"{x}\n" for x in lines))
        images.append(
            {
                "image": f"{name}.png",
                "split": split,
                "patient": pseudonym(patient_id),
                "reviewer": pseudonym(row["reviewer_id"]) if row["reviewer_id"] else None,
                "label_set_version": row["version"],
                "model": row["model"],
                "diseases": dict(Counter(label["disease"] for label in row["labels"])),
            }
        )
    names = "".join(f"  {i}: {name}\n" for i, name in enumerate(CLASS_NAMES))
    (out / "data.yaml").write_text(
        "# images/test holds the locked test set: score on it, never train on it.\n"
        f"path: {out.resolve()}\ntrain: images/train\nval: images/val\ntest: images/test\nnames:\n{names}"
    )
    # The locked test set again, in the format ml/eval/evaluate.py scores (with --images-dir images/test).
    (out / "test_ground_truth.json").write_text(json.dumps(dentex_ground_truth(test_set)) + "\n")
    manifest = {"snapshot": snapshot_id(rows), "images": images}
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    return manifest


def fetch(db) -> list[dict]:
    rows: list[dict] = []
    while True:
        page = (
            db.table("scan_label_sets")
            .select("*, scans(status, patient_id, patients(training_consent))")
            .order("id")
            .range(len(rows), len(rows) + PAGE - 1)
            .execute()
            .data
        )
        rows.extend(page)
        if len(page) < PAGE:
            return rows


def main() -> int:
    parser = argparse.ArgumentParser(description="Export reviewed scans as a YOLO dataset")
    parser.add_argument("--apply", action="store_true", help="Write files (default: dry run)")
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT, help="Parent folder")
    args = parser.parse_args()

    from app.core.config import settings
    from app.core.supabase_client import supabase_admin as db

    rows, skipped = select(fetch(db))
    splits = Counter(split_of(UUID(r["scans"]["patient_id"])) for r in rows)
    diseases = Counter(label["disease"] for r in rows for label in r["labels"])
    print(f"{len(rows)} scan(s) ready: {dict(splits)}; findings: {dict(diseases)}")
    for reason, count in skipped.items():
        print(f"  left out, {reason}: {count}")
    if not rows:
        return 0
    out = args.out / snapshot_id(rows)
    if out.exists():
        print(f"Nothing new: snapshot already exported to {out}")
        return 0
    if not args.apply:
        print(f"Dry run. Re-run with --apply to write {out}")
        return 0
    bucket = db.storage.from_(settings.SUPABASE_STORAGE_BUCKET)
    write(rows, out, bucket.download)
    print(f"Wrote {out}. Check the images for burned-in names before sharing them.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
