"""
DentalAI - Training Dashboard Domain Models
Developers only: how much of the clinics' reviewing has become training data, and how far it is
from a retrain.
"""

from pydantic import Field

from .base import BaseEntity


class SplitCounts(BaseEntity):
    scans: int = 0
    labels: dict[str, int] = Field(default_factory=dict, description="Lesions per disease")


class DiseaseAgreement(BaseEntity):
    """The dentist's verdicts on the AI's findings of one disease, plus lesions the AI missed."""

    disease: str
    confirmed: int = 0
    modified: int = 0
    rejected: int = 0
    added: int = Field(0, description="Drawn by the dentist: the AI missed them")


class Readiness(BaseEntity):
    train_scans: int
    train_scans_target: int
    test_lesions: int = Field(..., description="Lesions in the clinic's locked test split")
    test_lesions_target: int
    ready: bool


class TrainingSummary(BaseEntity):
    scans: dict[str, int] = Field(default_factory=dict, description="Scans by status")
    completed_reviews: int = Field(..., description="Scans with at least one label set")
    usable: int = Field(..., description="Completed reviews an export would include")
    contributing_dentists: int = Field(..., description="Dentists with at least one usable scan")
    excluded: dict[str, int] = Field(default_factory=dict, description="Reason -> scans")
    labels: dict[str, int] = Field(default_factory=dict, description="Usable lesions per disease")
    splits: dict[str, SplitCounts]
    ai_agreement: list[DiseaseAgreement]
    readiness: Readiness
