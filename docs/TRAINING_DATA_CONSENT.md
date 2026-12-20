# Training-data consent and sharing: draft template

> **Draft. Not legal advice.** This is a starting point for a lawyer who knows the data-protection
> law where the clinic operates (for example Egypt's Personal Data Protection Law No. 151 of 2020,
> or GDPR for EU patients). Health data is a special category almost everywhere: do not use it for
> training until the lawyer has signed off on the wording and the agreement below.

## Part A: Patient consent (one per patient)

**Use of my dental X-rays to improve the AI assistant**

My dentist uses an AI assistant that suggests findings on dental X-rays. The dentist checks and
corrects every suggestion. I am asked whether my X-rays, together with my dentist's corrections, may
be used to train future versions of the assistant.

If I agree:

- My X-rays and my dentist's findings are copied into a training set **without my name, date of
  birth, contact details or notes**. The image file is re-encoded, which strips the information
  stored inside it.
- Each X-ray carries only a random code. The key linking the code to me stays at the clinic.
- The training set is used only to build and test the dental AI. It is not sold, and it is not used
  to make decisions about me.
- [Who may access it: the clinic, and the software provider under a written agreement.]
- [How long it is kept, and where it is stored.]

Saying no does not change my treatment in any way.

I can withdraw consent at any time by telling the clinic. My X-rays will then be left out of every
**future** training set. A model already trained cannot "unlearn" one image; this is stated here so
that I know it.

☐ I agree  ☐ I do not agree

Name ____________ Signature ____________ Date ____________

For a child, a parent or guardian signs.

## Part B: How the system enforces it

| Promise | Where it is enforced |
|---|---|
| Only consenting patients | `patients.training_consent` (off by default). `backend/scripts/export_training_set.py` skips every other patient. |
| No name, birth date or notes | The export holds only the image, the boxes and a pseudonym. Dentist notes are never copied. |
| Metadata stripped | The export re-encodes every image to PNG, which drops EXIF and other embedded data. |
| Withdrawal | Untick consent on the patient. The next export leaves them out. Earlier exports must be deleted by hand: see Part C. |
| No accidental publication | `training-exports/` is gitignored. Exports never go into the repository. |

**Gaps a lawyer should know about:**

- A panoramic radiograph can sometimes be re-identified from distinctive dental work.
- Burned-in text on the image (a name or date printed by the X-ray unit) is **not** removed. Crop
  or mask it before upload, or add a check.

## Part C: Data-sharing agreement between clinic and provider (headings to fill in)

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
