"""
Which completed reviews can be trained on, and how far the clinics are from a retrain.
Pure functions over scan_label_sets rows joined to their scan and the patient's dentist:

    {..label set columns.., "scans": {"status", "patient_id", "patients": {"dentist_id"}}}

`accepted` is the set of dentist ids (as strings) who accepted the terms of use, which allow their
de-identified scans to be used for training.

scripts/export_training_set.py and the training dashboard both use `select`, so the dashboard
counts exactly what an export would write.
"""

from collections import Counter
from collections.abc import Collection, Iterable
from typing import Any
from uuid import UUID

from .yolo import CLASS_NAMES, split_of

# Rough targets, not hard rules: below them a retrain or a clinic test score is mostly noise.
# The DENTEX locked set the model is scored on has 50 panoramas and 182 lesions.
MIN_TRAIN_SCANS = 100
MIN_TEST_LESIONS = 50

SPLITS = ("train", "val", "test")
VERDICTS = ("confirmed", "modified", "rejected")


def latest_per_scan(rows: Iterable[dict]) -> list[dict]:
    latest: dict[str, dict] = {}
    for row in rows:
        known = latest.get(row["scan_id"])
        if known is None or row["version"] > known["version"]:
            latest[row["scan_id"]] = row
    return list(latest.values())


def dentist_of(row: dict) -> str | None:
    dentist = row["scans"]["patients"]["dentist_id"]
    return str(dentist) if dentist else None


def exclusion(row: dict, accepted: Collection[str]) -> str | None:
    """Why a scan's latest label set cannot be trained on, or None if it can."""
    scan = row["scans"]
    if dentist_of(row) not in accepted:
        return "dentist has not accepted the terms of use"
    if scan["status"] != "reviewed":
        return "changed since the review was completed"
    if row["modality"] != "panoramic":
        return "not a panoramic"
    if row["unlocated_missed"]:
        return "missed finding without a box"
    if not (row["storage_path"] and row["image_width"] and row["image_height"]):
        return "no stored image or size"
    return None


def select(rows: Iterable[dict], accepted: Collection[str]) -> tuple[list[dict], Counter]:
    """The latest label set of every usable scan, and why the others were left out."""
    usable, skipped = [], Counter()
    for row in latest_per_scan(rows):
        reason = exclusion(row, accepted)
        if reason:
            skipped[reason] += 1
        else:
            usable.append(row)
    return sorted(usable, key=lambda r: r["scan_id"]), skipped


def summarise(
    rows: Iterable[dict], scan_statuses: Iterable[str], accepted: Collection[str]
) -> dict[str, Any]:
    """Everything the training dashboard shows, as plain data (domain/training.py types it)."""
    latest = latest_per_scan(rows)
    usable, skipped = select(latest, accepted)

    splits = {name: {"scans": 0, "labels": Counter()} for name in SPLITS}
    for row in usable:
        split = splits[split_of(UUID(str(row["scans"]["patient_id"])))]
        split["scans"] += 1
        split["labels"].update(label["disease"] for label in row["labels"])

    # How the AI did, on every completed review (the terms govern training use, not this count).
    agreement = {name: Counter() for name in CLASS_NAMES}
    for row in latest:
        for pred in row.get("ai_prediction", []):
            if pred.get("verdict") in VERDICTS:
                agreement.setdefault(pred["disease"], Counter())[pred["verdict"]] += 1
        for label in row["labels"]:
            if label.get("source") == "dentist":
                agreement.setdefault(label["disease"], Counter())["added"] += 1

    train_scans = splits["train"]["scans"]
    test_lesions = sum(splits["test"]["labels"].values())
    return {
        "scans": dict(Counter(scan_statuses)),
        "completed_reviews": len(latest),
        "usable": len(usable),
        "contributing_dentists": len({dentist_of(row) for row in usable}),
        "excluded": dict(skipped),
        "labels": dict(sum((s["labels"] for s in splits.values()), Counter())),
        "splits": {
            name: {"scans": s["scans"], "labels": dict(s["labels"])} for name, s in splits.items()
        },
        "ai_agreement": [
            {
                "disease": disease,
                **{key: counts[key] for key in (*VERDICTS, "added")},
            }
            for disease, counts in agreement.items()
        ],
        "readiness": {
            "train_scans": train_scans,
            "train_scans_target": MIN_TRAIN_SCANS,
            "test_lesions": test_lesions,
            "test_lesions_target": MIN_TEST_LESIONS,
            "ready": train_scans >= MIN_TRAIN_SCANS and test_lesions >= MIN_TEST_LESIONS,
        },
    }
