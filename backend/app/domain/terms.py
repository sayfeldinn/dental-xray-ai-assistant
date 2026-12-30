"""
DentalAI - Terms of Use
Dentists accept the terms once, on first sign-in. The terms allow de-identified radiographs and the
dentist's labels to be sent to the DentalAI team to retrain the model, so a scan is used for
training only if the dentist who owns the patient accepted them.

The text lives in frontend/src/features/terms/terms.ts. Change the text, change the version: every
dentist is then asked to accept again (tests/test_terms.py checks the two versions match).
"""

from datetime import datetime

from .base import BaseEntity

TERMS_VERSION = "2026-12-29"


class TermsStatus(BaseEntity):
    version: str
    accepted: bool
    accepted_at: datetime | None = None


class TermsAcceptRequest(BaseEntity):
    version: str
