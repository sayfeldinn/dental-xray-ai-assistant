"""
Build the label set of a completed review. No database, HTTP or clock access here.

Dentists' free-text notes are left out on purpose: they can name the patient, and the model does
not train on them.
"""

from typing import Any
from uuid import UUID

from app.domain.feedback import FeedbackLog
from app.domain.finding import Finding
from app.domain.label_set import LabelSetCreate
from app.domain.scan import Scan


def build_label_set(
    scan: Scan,
    findings: list[Finding],
    version: int,
    reviewer_id: UUID | None,
    unlocated_missed: int = 0,
) -> LabelSetCreate:
    """`findings` must all be reviewed; the workflow refuses to complete a review otherwise."""
    raw = scan.raw_ml_output or {}
    return LabelSetCreate(
        scan_id=scan.id,
        version=version,
        reviewer_id=reviewer_id,
        modality=scan.scan_type,
        storage_path=scan.storage_path,
        image_width=scan.image_width,
        image_height=scan.image_height,
        model={
            **(raw.get("model") or {}),
            "confidence_threshold": raw.get("confidence_threshold"),
        },
        ai_prediction=[_prediction(f) for f in findings if f.source == "ai"],
        labels=[_label(f) for f in findings if f.review_status in ("confirmed", "modified")],
        unlocated_missed=unlocated_missed,
    )


def count_unlocated(logs: list[FeedbackLog], findings: list[Finding]) -> int:
    """
    Missed lesions reported by tooth only, and not drawn since. Training on such a scan would teach
    the model that there is nothing there.
    """
    drawn = {f.effective_tooth_fdi for f in findings if f.source == "dentist"}
    return sum(
        1
        for log in logs
        if log.correction_type == "false_negative"
        and not log.dentist_corrected_data.get("box")
        and log.dentist_corrected_data.get("tooth_fdi") not in drawn
    )


def _prediction(f: Finding) -> dict[str, Any]:
    return {
        "finding_id": str(f.id),
        "tooth_fdi": f.tooth_fdi,
        "disease": f.disease,
        "box": f.box,
        "confidence": f.disease_confidence,
        "verdict": f.review_status,
    }


def _label(f: Finding) -> dict[str, Any]:
    return {
        "finding_id": str(f.id),
        "source": f.source,
        "tooth_fdi": f.effective_tooth_fdi,
        "disease": f.effective_disease,
        "box": f.effective_box,
    }
