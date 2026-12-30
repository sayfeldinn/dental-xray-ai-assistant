-- ==============================================================================
-- DentalAI - Terms of use acceptance
-- Run once in the Supabase SQL editor of an existing project. Idempotent and additive.
--
-- Why: dentists accept the terms of use once, on first sign-in, instead of recording training
-- consent patient by patient. The terms say that de-identified radiographs and the dentist's
-- labels may be sent to the DentalAI team to retrain the model. A scan is exported for training
-- only if the dentist who owns the patient has accepted the terms.
--
-- patients.training_consent (20261219) is no longer read by the app. It is left in place, not
-- dropped, so older app versions keep working.
-- ==============================================================================

CREATE TABLE IF NOT EXISTS terms_acceptances (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    dentist_id UUID NOT NULL REFERENCES auth.users(id) ON DELETE CASCADE,
    terms_version VARCHAR(20) NOT NULL,   -- e.g. '2026-12-29'; a new version must be accepted again
    accepted_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (dentist_id, terms_version)
);

-- Same lockdown as every other table: only the backend (service-role key) reads or writes it.
ALTER TABLE terms_acceptances ENABLE ROW LEVEL SECURITY;
