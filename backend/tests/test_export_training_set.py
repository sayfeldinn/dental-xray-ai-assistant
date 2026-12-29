"""The training export: who is let in, and that nothing identifying gets out."""

import io
import json
from uuid import uuid4

import pytest

from scripts.export_training_set import select, snapshot_id, write

PATIENT = str(uuid4())
DENTIST = str(uuid4())
OTHER = str(uuid4())  # never accepted the terms
ACCEPTED = {DENTIST}


def row(version=1, dentist=DENTIST, status="reviewed", scan_id=None, **kw):
    return {
        "scan_id": scan_id or str(uuid4()),
        "version": version,
        "reviewer_id": str(uuid4()),
        "modality": "panoramic",
        "storage_path": f"patients/{PATIENT}/scan.jpg",
        "image_width": 100,
        "image_height": 50,
        "model": {"pipeline_version": "v3"},
        "labels": [{"disease": "Caries", "box": [10, 10, 30, 30], "tooth_fdi": "36"}],
        "unlocated_missed": 0,
        "scans": {
            "status": status,
            "patient_id": PATIENT,
            "patients": {"dentist_id": dentist},
        },
        **kw,
    }


def test_only_complete_located_reviews_of_dentists_who_accepted_the_terms_are_exported():
    good = row()
    rows, skipped = select(
        [good, row(dentist=OTHER), row(status="analyzed"), row(unlocated_missed=1)], ACCEPTED
    )
    assert rows == [good] and sum(skipped.values()) == 3


def test_only_the_latest_version_counts():
    old = row(version=1)
    new = row(version=2, scan_id=old["scan_id"])
    assert select([new, old], ACCEPTED)[0] == [new]
    assert snapshot_id([old]) != snapshot_id([new])


def test_the_export_holds_no_ids_names_or_image_metadata(tmp_path):
    image_module = pytest.importorskip("PIL.Image")
    image = image_module.new("RGB", (100, 50), "gray")
    exif = image.getexif()
    exif[0x010E] = "Jane Patient"  # ImageDescription
    buffer = io.BytesIO()
    image.save(buffer, format="JPEG", exif=exif)
    assert b"Jane Patient" in buffer.getvalue()

    r = row()
    out = tmp_path / "snap"
    write([r], out, lambda path: buffer.getvalue())
    everything = b"".join(p.read_bytes() for p in out.rglob("*") if p.is_file())
    for secret in ("Jane Patient", PATIENT, r["scan_id"], r["reviewer_id"]):
        assert secret.encode() not in everything
        assert not any(secret in str(p) for p in out.rglob("*"))
    [label] = out.glob("labels/*/*.txt")
    assert label.read_text() == "1 0.200000 0.400000 0.200000 0.400000\n"
    assert json.loads((out / "manifest.json").read_text())["images"][0]["split"] in (
        "train",
        "val",
        "test",
    )
    with pytest.raises(FileExistsError):  # a snapshot is never overwritten
        write([r], out, lambda path: buffer.getvalue())


def test_the_locked_test_patients_also_get_ground_truth_for_the_evaluator(tmp_path):
    image_module = pytest.importorskip("PIL.Image")
    from uuid import UUID

    from app.services.labels import split_of

    buffer = io.BytesIO()
    image_module.new("L", (100, 50)).save(buffer, format="PNG")
    by_split = {}
    while len(by_split) < 3:
        patient = uuid4()
        by_split.setdefault(split_of(patient), str(patient))
    rows = [
        row(scans={"status": "reviewed", "patient_id": p, "patients": {"dentist_id": DENTIST}})
        for p in by_split.values()
    ]
    write(rows, tmp_path / "snap", lambda path: buffer.getvalue())

    truth = json.loads((tmp_path / "snap" / "test_ground_truth.json").read_text())
    [test_image] = list((tmp_path / "snap" / "images" / "test").iterdir())
    assert [i["file_name"] for i in truth["images"]] == [test_image.name]
    assert truth["annotations"][0] | {"id": 0, "image_id": 0} == {
        "id": 0,
        "image_id": 0,
        "bbox": [10, 10, 20, 20],
        "category_id_1": 2,
        "category_id_2": 5,
        "category_id_3": 1,
    }
    assert split_of(UUID(by_split["test"])) == "test"
