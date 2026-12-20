"""
DentalAI - Label Set Domain Models
An immutable snapshot of one completed review: what the AI proposed, what the dentist says is
there, and which model made the proposal. Label sets are the training data for the next model.
"""

from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import Field

from .base import BaseEntity, IdentifiedEntity


class LabelSetCreate(BaseEntity):
    """One row of scan_label_sets, built by services/labels/builder.py."""

    scan_id: UUID
    version: int = Field(..., ge=1)
    reviewer_id: UUID | None = None
    modality: str = "panoramic"
    storage_path: str | None = None
    image_width: int | None = None
    image_height: int | None = None
    model: dict[str, Any] = Field(default_factory=dict)
    ai_prediction: list[dict[str, Any]] = Field(default_factory=list)
    labels: list[dict[str, Any]] = Field(default_factory=list)
    unlocated_missed: int = 0


class LabelSet(LabelSetCreate, IdentifiedEntity):
    created_at: datetime


class ReviewState(BaseEntity):
    """Whether a scan's review is complete, and whether it can be used for training."""

    scan_id: UUID
    complete: bool
    pending_findings: int
    latest: LabelSet | None = None
    usable_for_training: bool
    blockers: list[str] = Field(
        default_factory=list, description="Why the scan cannot be used for training yet"
    )
