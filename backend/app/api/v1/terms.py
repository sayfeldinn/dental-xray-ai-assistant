"""
DentalAI - Terms of Use Endpoints
Every dentist accepts the current terms once, before using the app. The terms allow de-identified
radiographs and labels to be sent to the DentalAI team for retraining.
"""

from fastapi import APIRouter, Depends, HTTPException, status

from app.api.deps import AuthenticatedDentist, get_current_dentist, get_terms
from app.domain.terms import TERMS_VERSION, TermsAcceptRequest, TermsStatus

router = APIRouter(prefix="/terms", tags=["terms"])


async def _status(terms, dentist: AuthenticatedDentist) -> TermsStatus:
    accepted_at = await terms.accepted_at(dentist.id, TERMS_VERSION)
    return TermsStatus(
        version=TERMS_VERSION, accepted=accepted_at is not None, accepted_at=accepted_at
    )


@router.get("", response_model=TermsStatus)
async def terms_status(
    terms=Depends(get_terms), dentist: AuthenticatedDentist = Depends(get_current_dentist)
):
    """The current terms version, and whether the signed-in dentist has accepted it."""
    return await _status(terms, dentist)


@router.post("/accept", response_model=TermsStatus)
async def accept_terms(
    body: TermsAcceptRequest,
    terms=Depends(get_terms),
    dentist: AuthenticatedDentist = Depends(get_current_dentist),
):
    """
    Record acceptance. `version` must be the current one, so a page showing older wording cannot
    accept the new terms (409: reload and read them again).
    """
    if body.version != TERMS_VERSION:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "The terms have changed. Reload the page and read them again.",
        )
    await terms.accept(dentist.id, TERMS_VERSION)
    return await _status(terms, dentist)
