/**
 * One colour per kind of finding, the same on the panoramic, the CBCT views and the reports, so a
 * dentist learns to read the colour before the label. Okabe-Ito palette: distinguishable with the
 * common forms of colour blindness. Review status is shown by the line, never by the colour.
 *
 * Change a colour here and every viewer follows. Agree changes with the dentists first: they are
 * the ones who learn these colours.
 */
import type { ReviewStatus } from "./types";

export interface FindingKind {
  label: string;
  /** Short code printed beside every box, so colour is never the only signal (and prints in grey). */
  code: string;
  color: string;
}

export const FINDING_KINDS = {
  caries: { label: "Caries", code: "C", color: "#E69F00" },
  deepCaries: { label: "Deep caries", code: "DC", color: "#D55E00" },
  periapical: { label: "Periapical lesion", code: "PA", color: "#CC79A7" },
  impacted: { label: "Impacted tooth", code: "IMP", color: "#0072B2" },
  canal: { label: "Nerve canal", code: "IAN", color: "#F0E442" },
  sinus: { label: "Maxillary sinus", code: "SIN", color: "#56B4E9" },
  existingWork: { label: "Existing work", code: "RX", color: "#009E73" },
  artefact: { label: "Artefact", code: "ART", color: "#94A3B8" },
} as const satisfies Record<string, FindingKind>;

export type FindingKindKey = keyof typeof FINDING_KINDS;

const BY_DISEASE: Record<string, FindingKindKey> = {
  Caries: "caries",
  "Deep Caries": "deepCaries",
  "Periapical Lesion": "periapical",
  Impacted: "impacted",
};

const UNKNOWN: FindingKind = { label: "Other", code: "?", color: "#F8FAFC" };

/** Style for a disease label as the API spells it ("Deep Caries"). */
export function diseaseKind(disease: string): FindingKind {
  const key = BY_DISEASE[disease];
  return key ? FINDING_KINDS[key] : UNKNOWN;
}

/** Kinds shown in the panoramic legend, in the order dentists read them. */
export const PANORAMIC_KINDS: FindingKindKey[] = ["caries", "deepCaries", "periapical", "impacted"];

/**
 * The line says how far the review has come: solid = the dentist agreed, dashed = still the AI's
 * guess, dotted and faded = rejected. Returned as multiples of the stroke width.
 */
export function statusLine(status: ReviewStatus): { dash: [number, number] | null; opacity: number } {
  if (status === "pending") return { dash: [4, 2.5], opacity: 1 };
  if (status === "rejected") return { dash: [1, 2], opacity: 0.45 };
  return { dash: null, opacity: 1 };
}
