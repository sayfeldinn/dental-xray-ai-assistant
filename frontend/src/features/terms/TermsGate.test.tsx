import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { TermsGate } from "./TermsGate";
import { TERMS_VERSION } from "./terms";
import { api } from "../../lib/api";
import { renderWithProviders } from "../../test/render";

vi.mock("../../lib/api", async (orig) => {
  const mod = await orig<typeof import("../../lib/api")>();
  return { ...mod, api: { ...mod.api, terms: vi.fn(), acceptTerms: vi.fn() } };
});
const terms = vi.mocked(api.terms);
const accept = vi.mocked(api.acceptTerms);

const gate = () => renderWithProviders(<TermsGate userId="u1" onSignOut={() => {}}><p>The app</p></TermsGate>);

beforeEach(() => { terms.mockReset(); accept.mockReset(); });

test("the app stays closed until the dentist accepts the terms", async () => {
  terms.mockResolvedValue({ version: TERMS_VERSION, accepted: false, accepted_at: null });
  accept.mockResolvedValue({ version: TERMS_VERSION, accepted: true, accepted_at: "2026-12-29T10:00:00Z" });
  gate();

  const button = await screen.findByRole("button", { name: "Accept and continue" });
  expect(screen.queryByText("The app")).not.toBeInTheDocument();
  expect(screen.getByText(/de-identified copy of the X-ray/)).toBeInTheDocument();
  expect(button).toBeDisabled();

  await userEvent.click(screen.getByRole("checkbox"));
  await userEvent.click(button);
  await waitFor(() => expect(screen.getByText("The app")).toBeInTheDocument());
  expect(accept).toHaveBeenCalledWith(TERMS_VERSION);
});

test("a dentist who already accepted goes straight in", async () => {
  terms.mockResolvedValue({ version: TERMS_VERSION, accepted: true, accepted_at: "2026-12-29T10:00:00Z" });
  gate();
  expect(await screen.findByText("The app")).toBeInTheDocument();
});
