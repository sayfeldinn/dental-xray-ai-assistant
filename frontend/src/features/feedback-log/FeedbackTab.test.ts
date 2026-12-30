import { describeChange } from "./FeedbackTab";
import type { FeedbackLog } from "../../lib/types";

const log = (ai: Record<string, unknown>, dentist: Record<string, unknown>): FeedbackLog => ({
  id: "l", scan_id: "s", stage: "finding_detection", correction_type: "misclassification", ai_original_data: ai,
  dentist_corrected_data: dentist, notes: null, created_at: "2026-10-20T09:00:00Z",
});

test("only differing fields are shown", () => {
  expect(describeChange(log({ tooth_fdi: "36", disease: "Caries", disease_confidence: 0.9 }, { tooth_fdi: "36", disease: "Deep Caries" })))
    .toEqual([{ field: "Disease", ai: "Caries", dentist: "Deep Caries" }]);
});

test("the decision is shown only for a rejection", () => {
  const rx = (decision: string) => log({ drug_name: "Ibuprofen", dosage: "400 mg" }, { drug_name: "Ibuprofen", dosage: "200 mg", decision });
  expect(describeChange(rx("modified")).map((c) => c.field)).toEqual(["Dosage"]);
  expect(describeChange(rx("rejected")).map((c) => c.field)).toEqual(["Dosage", "Decision"]);
});

test("a rejection shows the disease removed", () => {
  expect(describeChange(log({ tooth_fdi: "36", disease: "Caries" }, { tooth_fdi: "36", disease: null, review_status: "rejected" })))
    .toEqual([{ field: "Disease", ai: "Caries", dentist: "—" }]);
});

test("a renumbered tooth and a moved box are shown", () => {
  const ai = { tooth_fdi: "36", disease: "Caries", box: [10, 10, 50, 50] };
  expect(describeChange(log(ai, { tooth_fdi: "37", disease: "Caries", box: [12, 10, 52, 50], review_status: "modified" })))
    .toEqual([{ field: "Tooth", ai: "36", dentist: "37" }, { field: "Box", ai: "AI box", dentist: "moved" }]);
  // Confirming as-is repeats the AI's box and tooth: nothing to show.
  expect(describeChange(log(ai, { tooth_fdi: "36", disease: "Deep Caries", box: [10, 10, 50, 50] })).map((c) => c.field)).toEqual(["Disease"]);
});

test("a drawn missed finding shows the box as drawn", () => {
  expect(describeChange(log({ tooth_fdi: "46", disease: null, detected: false }, { tooth_fdi: "46", disease: "Caries", box: [1, 2, 30, 40] })))
    .toEqual([{ field: "Disease", ai: "—", dentist: "Caries" }, { field: "Box", ai: "—", dentist: "drawn" }]);
});
