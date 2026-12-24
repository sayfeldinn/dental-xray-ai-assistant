"""Adding the clinic's reviewed scans to the training mix without touching its locked test set."""

import json
import os
import sys

import pytest

TRAINING_DIR = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "training"
)
sys.path.insert(0, TRAINING_DIR)

from clinic_mix import CLASS_NAMES, find_export, merge, stage  # noqa: E402


def make_export(root, splits=None, names=CLASS_NAMES, label="1 0.5 0.5 0.1 0.1\n"):
    splits = splits or {"train": ["a", "b"], "val": ["c"], "test": ["d"]}
    for split, stems in splits.items():
        for kind in ("images", "labels"):
            (root / kind / split).mkdir(parents=True, exist_ok=True)
        for stem in stems:
            (root / "images" / split / f"{stem}.png").write_bytes(b"png")
            (root / "labels" / split / f"{stem}.txt").write_text(label)
    listed = "".join(f"  {i}: {n}\n" for i, n in enumerate(names))
    (root / "data.yaml").write_text(f"path: {root}\ntrain: images/train\nnames:\n{listed}")
    images = [{"image": f"{s}.png", "split": sp} for sp, ss in splits.items() for s in ss]
    (root / "manifest.json").write_text(json.dumps({"snapshot": "abc", "images": images}))
    return root


def test_train_is_oversampled_val_kept_and_the_locked_set_left_out(tmp_path):
    export = make_export(tmp_path / "in" / "abc")
    mix = stage(find_export(tmp_path / "in"), tmp_path / "work", oversample=3)
    assert len(mix.train) == 6 and len(mix.val) == 1
    assert mix.locked == {"d"}
    assert not any("/d.png" in p for p in mix.train + mix.val)
    assert all(os.path.islink(p) for p in mix.train + mix.val)
    assert os.path.islink(tmp_path / "work" / "clinic" / "labels" / "train" / "a.txt")
    assert mix.record == {
        "snapshot": "abc",
        "images": {"train": 2, "val": 1, "test": 1},
        "train_boxes": {"Caries": 2},
        "oversample": 3,
    }
    train, val = merge(["/x/dentex_1.png"], ["/x/dentex_2.png"], mix)
    assert len(train) == 7 and len(val) == 2
    assert os.path.realpath(mix.train[0]) == str((export / "images" / "train" / "a.png").resolve())


def test_a_locked_or_shared_image_never_reaches_training(tmp_path):
    mix = stage(make_export(tmp_path / "e"), tmp_path / "work")
    with pytest.raises(ValueError, match="locked test"):
        merge(["/elsewhere/d.png"], [], mix)
    with pytest.raises(ValueError, match="both train and val"):
        merge([], ["/elsewhere/a.png"], mix)


def test_exports_with_other_classes_or_bad_labels_are_refused(tmp_path):
    with pytest.raises(ValueError, match="differ"):
        stage(make_export(tmp_path / "a", names=("Caries", "Impacted")), tmp_path / "w1")
    with pytest.raises(ValueError, match="out of range"):
        stage(make_export(tmp_path / "b", label="7 0.5 0.5 0.1 0.1\n"), tmp_path / "w2")


def test_exactly_one_export_must_be_attached(tmp_path):
    make_export(tmp_path / "one")
    make_export(tmp_path / "two")
    with pytest.raises(ValueError, match="found 2"):
        find_export(tmp_path)


def test_class_order_matches_the_backend_export_and_the_pipeline():
    root = os.path.dirname(os.path.dirname(TRAINING_DIR))
    with open(os.path.join(root, "ml", "pipeline", "pipeline_config.json")) as fh:
        disease_map = json.load(fh)["disease_map"]
    assert [disease_map[str(i)] for i in range(len(CLASS_NAMES))] == list(CLASS_NAMES)
