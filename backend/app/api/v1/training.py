"""
DentalAI - Training Dashboard Endpoint
How much of the signed-in dentist's reviewing has become training data for the next model.
"""

from fastapi import APIRouter, Depends

from app.api.deps import AuthenticatedDentist, get_current_dentist, get_workflow
from app.domain.training import TrainingSummary
from app.services.clinical_workflow import ClinicalWorkflowService

router = APIRouter(prefix="/training", tags=["training"])


@router.get("/summary", response_model=TrainingSummary)
async def training_summary(
    workflow: ClinicalWorkflowService = Depends(get_workflow),
    dentist: AuthenticatedDentist = Depends(get_current_dentist),
):
    """
    Counts over the dentist's own patients only: completed reviews, which of them an export would
    use (and why the rest are held back), the train / val / locked-test split, and how often each
    kind of AI finding was confirmed, corrected, rejected or missed.
    """
    return await workflow.training_summary(dentist.id)
