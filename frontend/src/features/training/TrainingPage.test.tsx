import { screen } from "@testing-library/react";
import { TrainingPage, keptShare } from "./TrainingPage";
import { api } from "../../lib/api";
import type { TrainingSummary } from "../../lib/types";
import { renderWithProviders } from "../../test/render";

vi.mock("../../lib/api", async (orig) => {
  const mod = await orig<typeof import("../../lib/api")>();
  return { ...mod, api: { ...mod.api, trainingSummary: vi.fn() } };
});
const summary = vi.mocked(api.trainingSummary);

const data = (over: Partial<TrainingSummary> = {}): TrainingSummary => ({
  scans: { analyzed: 7, reviewed: 3 },
  completed_reviews: 4,
  usable: 3,
  contributing_dentists: 2,
  excluded: { "dentist has not accepted the terms of use": 1 },
  labels: { Caries: 5 },
  splits: {
    train: { scans: 2, labels: { Caries: 4 } },
    val: { scans: 0, labels: {} },
    test: { scans: 1, labels: { Caries: 1 } },
  },
  ai_agreement: [{ disease: "Caries", confirmed: 3, modified: 1, rejected: 4, added: 2 }],
  readiness: { train_scans: 2, train_scans_target: 100, test_lesions: 1, test_lesions_target: 50, ready: false },
  ...over,
});

test("shows progress, the reasons reviews are held back, and how the AI did", async () => {
  summary.mockResolvedValue(data());
  renderWithProviders(<TrainingPage />);

  expect(await screen.findByText("Not enough yet")).toBeInTheDocument();
  expect(screen.getByRole("progressbar", { name: "Panoramics to train on" })).toHaveAttribute("aria-valuenow", "2");
  expect(screen.getByText("Dentist has not accepted the terms of use")).toBeInTheDocument();
  expect(screen.getByText("50%")).toBeInTheDocument(); // 4 of 8 AI caries kept
});

test("with no completed reviews it says so instead of showing an empty table", async () => {
  summary.mockResolvedValue(data({ completed_reviews: 0, usable: 0, excluded: {}, ai_agreement: [] }));
  renderWithProviders(<TrainingPage />);
  expect(await screen.findByText(/No completed reviews yet/)).toBeInTheDocument();
  expect(screen.queryByText(/Why some reviews/)).not.toBeInTheDocument();
});

test("kept share ignores lesions the AI missed and is undefined with no proposals", () => {
  expect(keptShare({ disease: "Caries", confirmed: 1, modified: 1, rejected: 2, added: 9 })).toBe(0.5);
  expect(keptShare({ disease: "Caries", confirmed: 0, modified: 0, rejected: 0, added: 3 })).toBeNull();
});
