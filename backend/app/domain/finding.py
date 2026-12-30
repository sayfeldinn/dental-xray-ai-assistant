"""
DentalAI - Finding Domain Models
Individual tooth pathology detections with dentist validation.
"""

import math
import re
from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import AfterValidator, Field, model_validator

from .base import BaseEntity, IdentifiedEntity, TimestampedEntity

# Pathology classes emitted by the ML service (see docs/CLINICAL_GUIDELINES.md §1).
DISEASE_LABELS = ("Caries", "Deep Caries", "Periapical Lesion", "Impacted")

FDI_PATTERN = re.compile(r"^[1-4][1-8]$")
MIN_BOX_SIDE = 4  # image pixels; anything smaller is a slip of the mouse, not a lesion


def _check_fdi(value: str) -> str:
    if not FDI_PATTERN.match(value):
        raise ValueError(
            "tooth_fdi must be a permanent-tooth FDI code: quadrant 1-4 then tooth 1-8"
        )
    return value


def _check_disease(value: str) -> str:
    if value not in DISEASE_LABELS:
        raise ValueError(f"disease must be one of {', '.join(DISEASE_LABELS)}")
    return value


def _check_box(value: list[float]) -> list[float]:
    if len(value) != 4 or not all(math.isfinite(v) for v in value):
        raise ValueError("box must be four numbers: [x1, y1, x2, y2]")
    x1, y1, x2, y2 = value
    if x1 < 0 or y1 < 0:
        raise ValueError("box must lie inside the image")
    if x2 - x1 < MIN_BOX_SIDE or y2 - y1 < MIN_BOX_SIDE:
        raise ValueError("box is too small: drag from one corner of the lesion to the other")
    return value


# Values a dentist supplies. AI output is stored as received, so FindingBase does not use these.
ToothFdi = Annotated[str, AfterValidator(_check_fdi)]
DiseaseLabel = Annotated[str, AfterValidator(_check_disease)]
PixelBox = Annotated[list[float], AfterValidator(_check_box)]


class FindingBase(BaseEntity):
    """Core finding fields."""

    scan_id: UUID
    patient_id: UUID
    quadrant: int = Field(..., ge=1, le=4, description="Quadrant 1-4")
    tooth_id: int = Field(..., ge=1, le=8, description="Tooth position 1-8")
    tooth_fdi: str = Field(..., max_length=10, description="FDI notation e.g. '18', '27'")
    disease: str = Field(
        ..., max_length=50, description="Caries, Deep Caries, Periapical Lesion, Impacted"
    )
    disease_confidence: float | None = Field(
        None, ge=0.0, le=1.0, description="None for a finding the dentist drew"
    )
    tooth_confidence: float | None = Field(None, ge=0.0, le=1.0)
    association_confidence: float | None = Field(None, ge=0.0, le=1.0)
    box: list[float] = Field(..., description="Bounding box [x1, y1, x2, y2]")
    source: Literal["ai", "dentist"] = "ai"


class FindingCreate(FindingBase):
    """Schema for creating a new finding."""

    dentist_id: UUID | None = None
    review_status: str = "pending"
    dentist_notes: str | None = None
    reviewed_at: datetime | None = None
    reviewed_by: UUID | None = None


class DentistFindingCreate(BaseEntity):
    """A lesion the AI missed, drawn on the radiograph by the dentist."""

    scan_id: UUID
    tooth_fdi: ToothFdi
    disease: DiseaseLabel
    box: PixelBox
    dentist_notes: str | None = None


class FindingUpdate(BaseEntity):
    """
    Schema for a client-side finding update.

    Deliberately limited to `dentist_notes`. A review decision (review_status /
    confirmed_disease) must go through `POST /findings/review`, which enforces the clinical
    gate and writes the audit ledger row — letting clients set those fields here would allow a
    review to be changed without any audit trail.
    """

    dentist_notes: str | None = None


class Finding(FindingBase, IdentifiedEntity, TimestampedEntity):
    """Complete finding record from database."""

    dentist_id: UUID | None = None
    review_status: str = Field(default="pending")
    confirmed_disease: str | None = None
    confirmed_box: list[float] | None = None
    confirmed_tooth_fdi: str | None = None
    dentist_notes: str | None = None
    reviewed_at: datetime | None = None
    reviewed_by: UUID | None = None

    # What to act on: the dentist's correction always wins over the AI's output.
    @property
    def effective_disease(self) -> str:
        return self.confirmed_disease or self.disease

    @property
    def effective_tooth_fdi(self) -> str:
        return self.confirmed_tooth_fdi or self.tooth_fdi

    @property
    def effective_box(self) -> list[float]:
        return self.confirmed_box or self.box


class FindingListResponse(BaseEntity):
    """List of findings for a scan."""

    findings: list[Finding]
    total: int


class FindingReviewRequest(BaseEntity):
    """
    The dentist's verdict on a finding. `modified` carries every correction at once (disease, box,
    tooth); whatever is left out goes back to the AI's value.
    """

    finding_id: UUID
    review_status: str = Field(..., pattern="^(confirmed|rejected|modified)$")
    confirmed_disease: DiseaseLabel | None = None
    confirmed_box: PixelBox | None = None
    confirmed_tooth_fdi: ToothFdi | None = None
    dentist_notes: str | None = None
    dentist_id: UUID | None = None

    @model_validator(mode="after")
    def _corrections_match_the_verdict(self) -> "FindingReviewRequest":
        corrected = self.confirmed_disease or self.confirmed_box or self.confirmed_tooth_fdi
        if self.review_status == "modified" and not corrected:
            raise ValueError(
                "'modified' needs a correction: confirmed_disease, confirmed_box or confirmed_tooth_fdi"
            )
        if self.review_status != "modified" and corrected:
            raise ValueError("corrections are only allowed when review_status is 'modified'")
        return self
