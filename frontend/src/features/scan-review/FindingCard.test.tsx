import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { FindingCard } from "./FindingCard";
import { api } from "../../lib/api";
import type { Finding } from "../../lib/types";
import { renderWithProviders } from "../../test/render";

vi.mock("../../lib/api", async (orig) => {
  const mod = await orig<typeof import("../../lib/api")>();
  return { ...mod, api: { ...mod.api, reviewFinding: vi.fn(), removeFinding: vi.fn() } };
});
const review = vi.mocked(api.reviewFinding);
const remove = vi.mocked(api.removeFinding);

const finding = (over: Partial<Finding> = {}): Finding => ({
  id: "f1", scan_id: "s", patient_id: "p", quadrant: 3, tooth_id: 6, tooth_fdi: "36", disease: "Caries", disease_confidence: 0.8,
  box: [10, 20, 60, 90], review_status: "pending", confirmed_disease: null, dentist_notes: null, source: "ai", ...over,
});
const card = (f: Finding, draftBox: number[] | null = null, onAdjustBox = vi.fn()) =>
  renderWithProviders(<FindingCard finding={f} selected={false} onSelect={() => {}} draftBox={draftBox} onAdjustBox={onAdjustBox} onStopAdjusting={() => {}} />);

beforeEach(() => {
  review.mockReset().mockImplementation(async (r) => finding({ review_status: r.review_status }));
  remove.mockReset().mockResolvedValue(undefined);
});

test("confirming unchanged sends no corrections", async () => {
  card(finding());
  await userEvent.click(screen.getByRole("button", { name: "Confirm" }));
  await waitFor(() => expect(review).toHaveBeenCalledWith({ finding_id: "f1", review_status: "confirmed", dentist_notes: undefined }));
});

test("a renumbered tooth and a moved box are saved as one correction, the disease untouched", async () => {
  card(finding(), [12, 20, 62, 90]);
  const tooth = screen.getByLabelText("Tooth number (FDI)");
  await userEvent.clear(tooth);
  await userEvent.type(tooth, "37");
  await userEvent.click(screen.getByRole("button", { name: "Save correction" }));
  await waitFor(() => expect(review).toHaveBeenCalledWith({
    finding_id: "f1", review_status: "modified", dentist_notes: undefined,
    confirmed_disease: undefined, confirmed_tooth_fdi: "37", confirmed_box: [12, 20, 62, 90],
  }));
});

test("an impossible tooth number cannot be saved", async () => {
  card(finding());
  const tooth = screen.getByLabelText("Tooth number (FDI)");
  await userEvent.clear(tooth);
  await userEvent.type(tooth, "59");
  expect(screen.getByRole("button", { name: "Save correction" })).toBeDisabled();
});

test("adjusting the box starts from the box the dentist last saved", async () => {
  const onAdjust = vi.fn();
  card(finding({ review_status: "modified", confirmed_box: [5, 5, 40, 40] }), null, onAdjust);
  await userEvent.click(screen.getByRole("button", { name: "Change review" }));
  await userEvent.click(screen.getByRole("button", { name: "Adjust box" }));
  expect(onAdjust).toHaveBeenCalledWith([5, 5, 40, 40]);
});

test("a finding the dentist drew is removed, not rejected", async () => {
  vi.spyOn(window, "confirm").mockReturnValue(true);
  card(finding({ source: "dentist", disease_confidence: null, review_status: "confirmed" }));
  expect(screen.getByText(/missed by the AI/)).toBeInTheDocument();
  await userEvent.click(screen.getByRole("button", { name: "Change review" }));
  expect(screen.queryByRole("button", { name: /Reject/ })).toBeNull();
  await userEvent.click(screen.getByRole("button", { name: "Remove" }));
  await waitFor(() => expect(remove).toHaveBeenCalledWith("f1"));
});
