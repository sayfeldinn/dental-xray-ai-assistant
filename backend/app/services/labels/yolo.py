"""
Turn label sets into YOLO training labels, and decide which patients are held out for testing.
Pure functions; scripts/export_training_set.py does the reading and writing.
"""

import hashlib
from typing import Any
from uuid import UUID

# Class ids of the disease model. Must equal `disease_map` in ml/pipeline/pipeline_config.json,
# otherwise a retrained model would swap diseases (tests/test_labels.py checks it).
CLASS_NAMES = ("Impacted", "Caries", "Periapical Lesion", "Deep Caries")

HOLDOUT_PERCENT = 20
VAL_PERCENT = 10


def _bucket(patient_id: UUID) -> int:
    return int(hashlib.sha256(str(patient_id).encode()).hexdigest(), 16) % 100


def split_of(patient_id: UUID) -> str:
    """
    'test', 'val' or 'train'. Derived from the patient id alone, so one patient never appears in
    two splits and a patient never moves between them as more data arrives.
    """
    bucket = _bucket(patient_id)
    if bucket < HOLDOUT_PERCENT:
        return "test"
    return "val" if bucket < HOLDOUT_PERCENT + VAL_PERCENT else "train"


def yolo_lines(labels: list[dict[str, Any]], width: int, height: int) -> list[str]:
    """`class cx cy w h`, normalised to the image. An empty list is a valid 'nothing here' image."""
    lines = []
    for label in labels:
        x1, y1, x2, y2 = label["box"]
        x1, x2 = (min(max(x, 0), width) for x in (x1, x2))
        y1, y2 = (min(max(y, 0), height) for y in (y1, y2))
        values = (
            (x1 + x2) / 2 / width,
            (y1 + y2) / 2 / height,
            (x2 - x1) / width,
            (y2 - y1) / height,
        )
        class_id = CLASS_NAMES.index(label["disease"])
        lines.append(" ".join([str(class_id), *(f"{v:.6f}" for v in values)]))
    return lines
