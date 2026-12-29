# Training-data terms and sharing: draft

> **Draft. Not legal advice.** This is a starting point for a lawyer who knows the data-protection
> law where the clinic operates (for example Egypt's Personal Data Protection Law No. 151 of 2020,
> or GDPR for EU patients). Health data is a special category almost everywhere: do not use it for
> training until the lawyer has signed off on the wording and the agreement below.

## How it works (since 2026-12-29)

Dentists see nothing about training inside the app. On first sign-in they read and accept the
**terms of use**, which say that de-identified X-rays and their findings may be sent to the
DentalAI team to retrain the AI. The app stays closed until they accept. A scan is used for training
only if the dentist who owns the patient has accepted the terms.

- Wording shown to dentists: `frontend/src/features/terms/terms.ts` (version `2026-12-29`).
- Acceptance is recorded per dentist and version in `terms_acceptances`.
- New wording means a new version: every dentist is asked to accept again.
- The training dashboard is for developers only (`backend/scripts/set_developer.py`).

This replaced a per-patient consent box on the patient form (`patients.training_consent`, now
unused).

**Question for the lawyer, before real patient data is used:** the terms make the *dentist* agree
and confirm that patients were told and, where the law requires it, consented. Under most
health-data laws the *patient* is the data subject. Decide whether:

1. the clinic's own registration form must include a patient consent line (a suggested wording is
   below), or
2. de-identified data falls outside consent requirements where the clinic operates.

### Suggested line for the clinic's patient registration form

> My dentist uses an AI assistant on dental X-rays. De-identified copies of my X-rays and my
> dentist's findings (without my name, date of birth, contact details or notes) may be used to
> improve it. I can object at any time by telling the clinic; my X-rays will then be left out of
> future training. Objecting does not change my treatment.

## How the system keeps the promises in the terms

| Promise in the terms | Where it is enforced |
|---|---|
| Only dentists who accepted | `terms_acceptances`. `backend/scripts/export_training_set.py` skips every other dentist's scans. |
| No name, birth date, record numbers or notes | The export holds only the image, the boxes and a pseudonym. Dentist notes are never copied. |
| Information inside the file removed | The export re-encodes every image to PNG, which drops EXIF and other embedded data. |
| Text printed on the image removed | **Manual**: look through each export and crop or mask burned-in text before uploading it. Not automated yet. |
| A patient who objects is left out | **Manual today**: there is no per-patient switch any more. Delete that patient's scans from future exports by hand, and from exports already held (agreement below, item 6). Worth automating if objections happen. |
| No accidental publication | `training-exports/` is gitignored. Exports never go into the repository. Kaggle datasets are private. |

**Gaps a lawyer should know about:**

- A panoramic radiograph can sometimes be re-identified from distinctive dental work.
- The terms promise burned-in text is removed; today that depends on a person checking each export.

## Data-sharing agreement between clinic and provider (headings to fill in)

1. **Parties and roles.** The clinic is the controller; the provider is the processor for training.
2. **Purpose.** Only to train and evaluate the dental AI. No other use, no resale.
3. **Data.** De-identified radiographs and labels exported by the script above. Nothing else.
4. **Transfer and storage.** How exports move (encrypted), where they are stored, and in which country.
5. **Security.** Who has access, logging, and breach notification within [72 hours].
6. **Withdrawal.** The provider deletes a withdrawn patient's images from every export it holds
   within [30 days]. Models already trained are not retrained to remove them.
7. **Retention.** Exports are deleted after [N years] or at the end of the agreement.
8. **Sub-processors.** Cloud providers used for training must be named in advance. Today
   that is Kaggle (Google): exports are uploaded there as a private dataset to train on.
9. **Audit.** The clinic may ask for the export manifests (`manifest.json`) to check what was used.
10. **Ethics approval.** Confirm whether a research ethics committee must approve this use.
