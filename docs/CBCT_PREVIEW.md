# CBCT concept preview

A demo of how DentalAI would help a dentist **read a CBCT scan**. CBCT scans are 3D cone-beam CT
scans, and dentists say these are much harder to read than panoramic X-rays. The preview lives
inside the existing app at `/patients/:patientId/cbct`. You reach it from a patient's
**CBCT studies → Open sample CBCT study** card.

## What is real and what is simulated

| Part | Status |
|---|---|
| The scan | **Real.** It is a public sample CBCT from 3D Slicer (`CBCTDentalSurgery`, 0.5 mm voxels). The patient has orthodontic brackets and a root-filled lower-left first molar. |
| Axial, coronal, sagittal and 3D views, plus the panoramic reconstruction | **Real.** They are computed from the scan. |
| Nerve (inferior alveolar) canal path | Traced **by hand** on the scan. An AI does not detect it. |
| Findings, confidence %, and the "processing" steps | **Simulated.** Every finding points at a real feature in this scan, but no AI model analyses CBCT yet. The page says so in a banner. |
| Drug safety checks in the treatment plan | **Real.** They use the same `/prescriptions/check` rules as the panoramic X-ray flow. For example, the patient Mona El-Sayed's penicillin allergy makes Amoxicillin *Contraindicated* (rule R-01). |

## 2-minute demo path

Log in with the demo account. The credentials are in the gitignored `.env`.

1. **Patient page.** Open **Mona El-Sayed**. Point out her allergies, then click **Open sample CBCT
   study**.
2. **Processing.** A short simulated pipeline runs (orient, segment, trace the canal, flag
   findings). You can press *Skip*.
3. **Guided reading.** This is the pitch: *"CBCT is hard to read, so the system walks you through
   it."*
   - The four views are linked. Clicking any point moves every view to it.
   - The 3D view and the panoramic both show the nerve canal.
   - The checklist covers each region a dentist must review, so nothing is missed.
   - Click the **tooth 36** finding. Every view jumps to the root tip, and the card explains in
     plain language what you are looking at, where to look, and the next step. It also shows the
     distance from the root tip to the canal.
   - Click the **tooth 37** finding. The roots touch the nerve canal, which matters before an
     extraction.
   - **Confirm** or **Reject** findings. The dentist stays in charge.
4. **Report.** Only the confirmed findings appear here, with the regions reviewed. It can be
   printed.
5. **Treatment plan.** Each suggested drug is checked live against the patient's record.
   Amoxicillin is flagged **Contraindicated** because of the penicillin allergy.

## Running it

The viewer files (about 14 MB) are **generated locally and are not committed**, because the sample's
licence is not stated. Build them once on each machine:

```bash
pip install SimpleITK scikit-image scipy numpy pillow
scripts/cbct_demo/fetch_sample.sh   # downloads the sample, writes frontend/public/cbct-demo/
docker compose up -d --build frontend   # or: cd frontend && npm run dev
```

All the hand-placed content lives in [`scripts/cbct_demo/spec.py`](../scripts/cbct_demo/spec.py):
findings, canal points, arch curve and checklist. To change it, edit that file and re-run the script.

## From preview to a real CBCT assistant

- **DICOM upload and storage.** Upload a series, then convert it to a volume on the backend.
- **3D models.** Segment the teeth and the nerve canal, then detect lesions. Public labelled
  datasets exist, such as ToothFairy (canal) and CTooth (teeth), but this needs a GPU and several
  weeks of training and validation.
- **Clinical validation** by dentists before any finding is shown as more than a suggestion.
