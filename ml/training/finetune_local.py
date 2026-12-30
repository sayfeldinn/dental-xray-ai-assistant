"""Fine-tune the production disease model on a laptop (Apple Silicon GPU, or CPU).

Starts from the shipped ``ml/weights/disease_best.pt`` and trains on the
dentists' reviewed scans (a clinic export) mixed with a DENTEX replay set, so the
model learns the clinic without forgetting the public data. This is the small,
cheap alternative to the full Kaggle retrain (``15_retrain_with_clinic_labels``)::

    ml/.venv-train/bin/python ml/training/finetune_local.py \\
        --export training-exports/<snapshot> --name clinic-2027-01

The result is a *candidate* weights folder; ``ml/weights`` is never touched. Score
it on both locked test sets and let ``ml/eval/promote.py`` decide (the script
prints the commands). ``--smoke`` trains one short epoch on the replay set alone,
to check this machine can train; its output is not a candidate.
"""

import argparse
import json
import shutil
import sys
from datetime import UTC, datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path.insert(0, str(HERE))

import clinic_mix  # noqa: E402

WEIGHTS = REPO / "ml" / "weights"
REPLAY = HERE / "data" / "dentex_replay"
RUNS = HERE / "runs"

# v3's augmentation (06_train_pathology_v3), with a fine-tuning learning rate.
TRAIN_ARGS = {
    "optimizer": "AdamW",
    "lr0": 0.0005,
    "warmup_epochs": 1,
    "cos_lr": True,
    "patience": 8,
    "fliplr": 0.5,  # safe: disease labels are position-independent
    "flipud": 0.0,
    "mosaic": 0.5,
    "close_mosaic": 3,
    "degrees": 5.0,
    "translate": 0.1,
    "scale": 0.3,
    "hsv_h": 0.015,
    "hsv_s": 0.3,
    "hsv_v": 0.3,
    "seed": 42,
    "deterministic": True,
    "workers": 2,
}


def replay_lists(replay):
    """Train and val images of a YOLO folder (``images/{train,val}/*.png``)."""
    return tuple(
        [str(p) for p in sorted((Path(replay) / "images" / split).glob("*.png"))]
        for split in ("train", "val")
    )


def build_dataset(out, replay=None, export=None, oversample=3):
    """Write ``train.txt``, ``val.txt`` and ``data.yaml`` under ``out``; return what went in."""
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    train, val = replay_lists(replay) if replay else ([], [])
    record = {"replay": {"train": len(train), "val": len(val)}, "clinic": None}
    if export:
        mix = clinic_mix.stage(export, out, oversample=oversample)
        train, val = clinic_mix.merge(train, val, mix)
        record["clinic"] = mix.record
    if not train or not val:
        raise ValueError("no training or no validation images: give --export and/or --replay")
    (out / "train.txt").write_text("\n".join(train) + "\n")
    (out / "val.txt").write_text("\n".join(val) + "\n")
    names = "".join(f"  {i}: {n}\n" for i, n in enumerate(clinic_mix.CLASS_NAMES))
    (out / "data.yaml").write_text(f"path: {out}\ntrain: train.txt\nval: val.txt\nnames:\n{names}")
    return record


def candidate_folder(best, dest, weights=WEIGHTS):
    """Production weights with the new disease model swapped in."""
    dest = Path(dest)
    dest.mkdir(parents=True, exist_ok=True)
    for pt in Path(weights).glob("*.pt"):
        shutil.copy2(pt, dest / pt.name)
    shutil.copy2(best, dest / "disease_best.pt")
    return dest


def pick_device():
    import torch

    if torch.backends.mps.is_available():
        return "mps"
    return 0 if torch.cuda.is_available() else "cpu"


def main(argv=None):
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("--export", type=Path, help="training-exports/<snapshot> folder")
    ap.add_argument("--replay", type=Path, default=REPLAY, help="DENTEX replay folder")
    ap.add_argument("--base", type=Path, default=WEIGHTS / "disease_best.pt")
    ap.add_argument("--name", default=datetime.now(UTC).strftime("finetune-%Y%m%d-%H%M"))
    ap.add_argument("--epochs", type=int, default=20)
    ap.add_argument("--imgsz", type=int, default=1024)
    ap.add_argument("--batch", type=int, default=4, help="4 fits in 16 GB at 1024 px")
    ap.add_argument("--oversample", type=int, default=3, help="repeats of each clinic image")
    ap.add_argument("--device", default=None, help="mps, cpu or a CUDA index (default: best)")
    ap.add_argument("--smoke", action="store_true", help="1 short epoch on replay only")
    args = ap.parse_args(argv)

    if not args.export and not args.smoke:
        sys.exit("--export is required (or --smoke to test the machine)")
    if not args.replay.exists():
        sys.exit(f"no replay set at {args.replay}: run ml/training/fetch_dentex_replay.py first")
    run = RUNS / (args.name + ("-smoke" if args.smoke else ""))
    if run.exists():
        sys.exit(f"{run} exists: pick another --name")

    record = build_dataset(
        run / "data", args.replay, None if args.smoke else args.export, args.oversample
    )
    from ultralytics import YOLO

    device = args.device or pick_device()
    model = YOLO(str(args.base))
    model.train(
        data=str(run / "data" / "data.yaml"),
        epochs=1 if args.smoke else args.epochs,
        fraction=0.1 if args.smoke else 1.0,
        imgsz=args.imgsz,
        batch=args.batch,
        device=device,
        project=str(run),
        name="train",
        exist_ok=True,
        **TRAIN_ARGS,
    )
    best = run / "train" / "weights" / "best.pt"
    manifest = {
        "base": (
            str(args.base.relative_to(REPO)) if args.base.is_relative_to(REPO) else str(args.base)
        ),
        "smoke_test": args.smoke,
        "device": str(device),
        "args": {
            k: v for k, v in vars(args).items() if k in ("epochs", "imgsz", "batch", "oversample")
        },
        "data": record,
        "finished_at": datetime.now(UTC).isoformat(timespec="seconds"),
    }
    (run / "run_manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    if args.smoke:
        print(f"\nSmoke test done on {device}: {best} (not a candidate).")
        return 0

    cand = candidate_folder(best, run / "candidate")
    export = args.export
    print(f"\nCandidate weights: {cand}  (ml/weights untouched)\nNext, score and decide:\n")
    print(
        f"  DENTEX_MODEL_DIR={cand} python ml/eval/evaluate.py --local --images-dir <dentex val xrays> "
        f"--gt <validation_triple.json> --out-dir {run}/eval/locked50"
    )
    print(
        f"  DENTEX_MODEL_DIR={cand} python ml/eval/evaluate.py --local --images-dir {export}/images/test "
        f"--gt {export}/test_ground_truth.json --out-dir {run}/eval/clinic"
    )
    print("  (and the same two without DENTEX_MODEL_DIR for the production model)")
    print(
        f"  python ml/eval/promote.py --incumbent v3 --candidate {args.name} --set ... --record ..."
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
