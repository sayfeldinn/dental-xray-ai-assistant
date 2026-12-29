"""
DentalAI - Training Dashboard Endpoint (developers only)
How much of the clinics' reviewing has become training data for the next model. Dentists never see
this: they only accept the terms of use (api/v1/terms.py).
"""

from fastapi import APIRouter, Depends

from app.api.deps import AuthenticatedDentist, get_developer, get_workflow
from app.domain.training import TrainingSummary
from app.services.clinical_workflow import ClinicalWorkflowService

router = APIRouter(prefix="/training", tags=["training"])


@router.get("/summary", response_model=TrainingSummary)
async def training_summary(
    workflow: ClinicalWorkflowService = Depends(get_workflow),
    _developer: AuthenticatedDentist = Depends(get_developer),
):
    """
    Across all clinics: completed reviews, which of them an export would use (and why the rest are
    held back), the train / val / locked-test split, and how often each kind of AI finding was
    confirmed, corrected, rejected or missed. 403 unless the user has the developer role.
    """
    return await workflow.training_summary()
