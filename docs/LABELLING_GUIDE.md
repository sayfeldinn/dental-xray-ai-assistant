# Labelling guide: reviewing a panoramic so it can train the AI

**Draft for the reviewing dentists. Agree it together before the first labels are exported.**

Every scan you finish becomes training data for the next model. Two dentists who label the same
lesion differently teach the model two different things. Please follow these rules so the labels
agree.

## 1. What to label

The current model knows four findings. Label only these four, so the labels match what it learns.

| Finding | Colour | Code | Label it when |
|---|---|---|---|
| Caries | orange | C | Radiolucency in enamel or dentine that does not reach the pulp. |
| Deep caries | red-orange | DC | Radiolucency reaching the inner third of dentine or the pulp. |
| Periapical lesion | purple | PA | Widened PDL space or radiolucency at the apex. |
| Impacted tooth | blue | IMP | A tooth that cannot erupt into its normal position. |

Use the finding notes for anything else you want to record, such as bone loss, cysts or existing
work. Notes stay with the clinic: they never go into a training export.

## 2. The line tells you the review status

- **Dashed:** the AI's guess, which you have not reviewed yet.
- **Solid:** you agreed with it or corrected it.
- **Faded dots:** you rejected it.

## 3. For every AI box

1. **Right finding, right tooth, box fits:** Confirm.
2. **Not there:** Reject (false positive).
3. **Real, but something is wrong:** correct it, then press Save correction.
   - The finding type is wrong: change the diagnosis.
   - The tooth number is wrong: type the FDI number. The tooth is the one the lesion is on, not the neighbour the box overlaps.
   - The box is wrong: press Adjust box, then move it or drag a corner.

## 4. Drawing a box

- Draw it tight around the **lesion**, not around the whole tooth. Impacted teeth are the exception: box the whole tooth.
- One box per lesion. Two separate carious lesions on one tooth get two boxes.
- A lesion spanning two teeth gets one box per tooth.
- If you are unsure a lesion is there, do not draw it. Write a note instead. An uncertain box teaches the model to be uncertain.

## 5. Lesions the AI missed

Press **Draw a missed finding**, drag around the lesion, then fill in the tooth and the finding.
Each drawn missed finding is the most valuable label you produce, because it is exactly what the
model cannot yet see.

## 6. Finish the scan

Press **Mark review complete** only when you have looked at the **whole** radiograph, not just the
boxes. Completing tells the training set that anything without a box is healthy. A box you missed
becomes a lesson that the lesion is not a lesion.

If you change anything afterwards, the review reopens. Complete it again and a new version of the
labels is saved. The old version is kept.

## 7. What is not used for training

A completed scan is left out of the training export when:

- the dentist has not accepted the terms of use (asked once, on first sign-in; see
  [TRAINING_DATA_CONSENT.md](TRAINING_DATA_CONSENT.md));
- an old missed-lesion report has no box: draw the box on that tooth to settle it;
- the radiograph is not a panoramic. CBCT labelling comes later.

## Open questions for the reviewing dentists

- Should deep caries be decided by depth on the radiograph alone, or by clinical findings too?
- Should we add classes the model does not have yet (bone loss, existing restorations, root
  remnants)? Every new class needs a few hundred examples before it is useful.
- Should a second dentist review a sample of scans, so we can measure how often reviewers agree?
