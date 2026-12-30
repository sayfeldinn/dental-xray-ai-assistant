/**
 * The terms of use every dentist accepts once, before using DentalAI.
 *
 * DRAFT wording: have a lawyer review it before real patients' data is used (docs/TRAINING_DATA_CONSENT.md).
 * Changing the text? Change TERMS_VERSION here AND in backend/app/domain/terms.py (a test checks they
 * match). Every dentist is then asked to accept again.
 */

export const TERMS_VERSION = "2026-12-29";

export interface TermsSection {
  heading: string;
  paragraphs?: string[];
  bullets?: string[];
}

export const TERMS: TermsSection[] = [
  {
    heading: "1. What DentalAI is",
    paragraphs: [
      "DentalAI is a research prototype that suggests findings on dental X-rays and proposes treatment options. It is not a medical device. Every suggestion is checked by you, and you remain responsible for every diagnosis, treatment and prescription.",
    ],
  },
  {
    heading: "2. Your account and your patients' records",
    paragraphs: [
      "Keep your sign-in details to yourself. Only you can see the patients you add. You confirm that you are allowed to enter your patients' information and X-rays into DentalAI.",
    ],
  },
  {
    heading: "3. Use of de-identified data to improve the AI",
    paragraphs: [
      "When you mark a scan's review complete, a de-identified copy of the X-ray and of your findings (the boxes, tooth numbers and diagnoses you confirmed, corrected or added) may be sent to the DentalAI team to retrain and test the AI.",
      "Before anything is sent:",
    ],
    bullets: [
      "The patient's name, date of birth, contact details, record numbers and your notes are removed.",
      "The image is re-saved, which removes the information stored inside the file. Each X-ray carries only a random code.",
      "Text printed on the image itself is checked for and removed by the DentalAI team before training.",
    ],
  },
  {
    heading: "4. How we use and protect it",
    bullets: [
      "Only to train and test the DentalAI models. It is never sold, and never used to make decisions about a patient.",
      "Only the DentalAI team can access it. Training may run on cloud computing services (currently Kaggle, by Google) in private, access-controlled storage.",
      "We keep it only as long as it is needed to build and test the models.",
    ],
  },
  {
    heading: "5. Your patients",
    paragraphs: [
      "You confirm that your patients have been told their de-identified X-rays may be used to improve the software, and that you have their consent where the law that applies to your clinic requires it.",
      "If a patient objects, contact the DentalAI team: their X-rays will be left out of all future training. A model that has already been trained cannot remove what it learned from a single image.",
    ],
  },
  {
    heading: "6. Changes to these terms",
    paragraphs: ["If these terms change, you will be asked to read and accept them again before continuing."],
  },
];
