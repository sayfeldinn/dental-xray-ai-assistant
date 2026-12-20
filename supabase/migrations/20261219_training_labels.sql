-- ==============================================================================
-- DentalAI - Training labels (correction and retraining loop)
-- Run once in the Supabase SQL editor of an existing project. Idempotent and additive:
-- older versions of the app keep working after it.
--
-- Why: a dentist's corrections could not be used for retraining. Box and tooth corrections had
-- nowhere to go, a missed lesion was stored without its location, and nothing recorded that every
-- finding on a scan had been checked. After this migration:
--   * findings keep the AI's own output and the dentist's corrected box / tooth side by side, and
--     can be drawn by the dentist (source = 'dentist', which has no AI confidence);
--   * scan_label_sets holds one immutable, versioned snapshot per completed review;
--   * patients.training_consent decides whether a patient's scans may be exported for training.
-- ==============================================================================

-- 1. Findings: dentist-drawn findings and box / tooth corrections ------------------------
ALTER TABLE findings ADD COLUMN IF NOT EXISTS source VARCHAR(10) NOT NULL DEFAULT 'ai';
ALTER TABLE findings ADD COLUMN IF NOT EXISTS confirmed_box JSONB;
ALTER TABLE findings ADD COLUMN IF NOT EXISTS confirmed_tooth_fdi VARCHAR(10);
ALTER TABLE findings ALTER COLUMN disease_confidence DROP NOT NULL;

ALTER TABLE findings DROP CONSTRAINT IF EXISTS findings_source_check;
ALTER TABLE findings ADD CONSTRAINT findings_source_check CHECK (source IN ('ai', 'dentist'));
ALTER TABLE findings DROP CONSTRAINT IF EXISTS findings_ai_confidence_check;
ALTER TABLE findings ADD CONSTRAINT findings_ai_confidence_check
    CHECK (source = 'dentist' OR disease_confidence IS NOT NULL);

-- 2. Ledger: two new kinds of correction -------------------------------------------------
ALTER TABLE clinical_feedback_logs
    DROP CONSTRAINT IF EXISTS clinical_feedback_logs_correction_type_check;
ALTER TABLE clinical_feedback_logs ADD CONSTRAINT clinical_feedback_logs_correction_type_check
    CHECK (correction_type IN (
        'false_positive', 'false_negative', 'misclassification', 'box_adjusted',
        'tooth_renumbered', 'drug_override', 'dosage_adjusted', 'custom_note'
    ));

-- 3. Consent: off until the clinic records it --------------------------------------------
ALTER TABLE patients ADD COLUMN IF NOT EXISTS training_consent BOOLEAN NOT NULL DEFAULT FALSE;

-- 4. Label sets --------------------------------------------------------------------------
-- Cascades from scans, so deleting a patient or a scan also deletes its training labels.
CREATE TABLE IF NOT EXISTS scan_label_sets (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    scan_id UUID NOT NULL REFERENCES scans(id) ON DELETE CASCADE,
    version INT NOT NULL CHECK (version >= 1),
    reviewer_id UUID REFERENCES auth.users(id) ON DELETE SET NULL,
    modality VARCHAR(20) NOT NULL DEFAULT 'panoramic',
    storage_path TEXT,
    image_width INT,
    image_height INT,
    model JSONB NOT NULL DEFAULT '{}'::jsonb,          -- weights / pipeline that made the prediction
    ai_prediction JSONB NOT NULL DEFAULT '[]'::jsonb,  -- what the AI proposed
    labels JSONB NOT NULL DEFAULT '[]'::jsonb,         -- what the dentist says is there
    unlocated_missed INT NOT NULL DEFAULT 0,           -- missed lesions reported without a box
    created_at TIMESTAMPTZ DEFAULT NOW(),
    UNIQUE (scan_id, version)
);
ALTER TABLE scan_label_sets ENABLE ROW LEVEL SECURITY;  -- no policies: backend only
