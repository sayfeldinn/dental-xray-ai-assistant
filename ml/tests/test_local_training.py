"""Laptop fine-tuning: the replay sample and the dataset it trains on (no torch needed)."""

import os
import sys

import pytest

TRAINING_DIR = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "training"
)
sys.path.insert(0, TRAINING_DIR)

from fetch_dentex_replay import choose, yolo_labels  # noqa: E402
from finetune_local import build_dataset, candidate_folder  # noqa: E402
from test_clinic_mix import make_export  # noqa: E402


def test_dentex_boxes_become_normalised_disease_labels_clipped_to_the_image():
    coco = {
        "images": [
            {"id": 1, "file_name": "train_1.png", "width": 200, "height": 100},
            {"id": 2, "file_name": "train_2.png", "width": 200, "height": 100},
        ],
        "annotations": [
            {"image_id": 1, "bbox": [20, 10, 40, 20], "category_id_3": 3},
            {"image_id": 1, "bbox": [190, 90, 30, 30], "category_id_3": 1},  # runs off the edge
            {"image_id": 1, "bbox": [5, 5, 0.5, 9], "category_id_3": 0},  # too thin: dropped
        ],
    }
    labels = yolo_labels(coco)
    assert labels["train_1.png"] == [
        "3 0.200000 0.200000 0.200000 0.200000",
        "1 0.975000 0.950000 0.050000 0.100000",
    ]
    assert labels["train_2.png"] == []


def test_the_sample_is_seeded_labelled_and_split():
    labels = {f"train_{i}.png": (["1 0.5 0.5 0.1 0.1"] if i % 5 else []) for i in range(50)}
    a, b = choose(labels, 20, 0.1, 42), choose(labels, 20, 0.1, 42)
    assert a == b and len(a["val"]) == 2 and len(a["train"]) == 18
    assert not set(a["val"]) & set(a["train"])
    assert all(labels[n] for n in a["train"] + a["val"])  # no empty images


def replay_folder(root, train=("r1", "r2"), val=("r3",)):
    for split, stems in (("train", train), ("val", val)):
        (root / "images" / split).mkdir(parents=True)
        for s in stems:
            (root / "images" / split / f"{s}.png").write_bytes(b"png")
    return root


def test_dataset_mixes_replay_with_the_clinic_and_keeps_its_test_set_out(tmp_path):
    replay = replay_folder(tmp_path / "replay")
    export = make_export(tmp_path / "export")
    record = build_dataset(tmp_path / "run", replay, export, oversample=2)
    train = (tmp_path / "run" / "train.txt").read_text().split()
    val = (tmp_path / "run" / "val.txt").read_text().split()
    assert len(train) == 2 + 2 * 2 and len(val) == 1 + 1
    assert not any(p.endswith("/d.png") for p in train + val)  # d is the locked test image
    assert record["replay"] == {"train": 2, "val": 1} and record["clinic"]["oversample"] == 2
    assert "3: Deep Caries" in (tmp_path / "run" / "data.yaml").read_text()


def test_a_dataset_without_validation_images_is_refused(tmp_path):
    with pytest.raises(ValueError, match="no training or no validation"):
        build_dataset(tmp_path / "run", replay_folder(tmp_path / "r", val=()))


def test_the_candidate_is_production_with_the_new_disease_model(tmp_path):
    weights = tmp_path / "weights"
    weights.mkdir()
    for name in ("tooth_best.pt", "disease_best.pt"):
        (weights / name).write_text(f"prod {name}")
    best = tmp_path / "best.pt"
    best.write_text("new")
    cand = candidate_folder(best, tmp_path / "cand", weights)
    assert (cand / "disease_best.pt").read_text() == "new"
    assert (cand / "tooth_best.pt").read_text() == "prod tooth_best.pt"
    assert (weights / "disease_best.pt").read_text() == "prod disease_best.pt"
