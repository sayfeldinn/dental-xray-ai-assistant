"""
DentalAI - Feedback Domain Models (Step 6)
Append-only ledger of where the dentist departed from what the AI proposed.
"""

from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import Field

from .base import BaseEntity, IdentifiedEntity
from .finding import DiseaseLabel, PixelBox, ToothFdi

# Mirror the CHECK constraints in supabase/schema.sql (clinical_feedback_logs).
FeedbackStage = Literal["finding_detection", "treatment_recommendation", "prescription_dosing"]
CorrectionType = Literal[
    "false_positive",
    "false_negative",
    "misclassification",
    "box_adjusted",
    "tooth_renumbered",
    "drug_override",
    "dosage_adjusted",
    "custom_note",
]


class FeedbackLogCreate(BaseEntity):
    """One ledger row, built by services/feedback/builder.py."""

    scan_id: UUID
    stage: FeedbackStage
    correction_type: CorrectionType
    ai_original_data: dict[str, Any]
    dentist_corrected_data: dict[str, Any]
    notes: str | None = None
    dentist_id: UUID | None = None


class FeedbackLog(FeedbackLogCreate, IdentifiedEntity):
    created_at: datetime


class MissedFindingReport(BaseEntity):
    """
    The dentist saw a lesion the model did not flag (a false negative). Without a box the lesion
    cannot be located, so its scan is held back from training: prefer `POST /findings`.
    """

    scan_id: UUID
    tooth_fdi: ToothFdi = Field(..., description="FDI notation, e.g. '36'")
    disease: DiseaseLabel
    box: PixelBox | None = None
    notes: str | None = None
    dentist_id: UUID | None = None


class FeedbackListResponse(BaseEntity):
    logs: list[FeedbackLog]
    total: int


class FeedbackSummary(BaseEntity):
    """Counts the review UI reads; computed from the ledger, never stored."""

    total: int
    by_stage: dict[str, int]
    by_correction_type: dict[str, int]
