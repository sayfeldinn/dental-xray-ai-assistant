/**
 * CBCT concept preview: data contract and loaders.
 *
 * Everything here is produced offline by scripts/cbct_demo/build_assets.py from a public sample
 * CBCT and served from /cbct-demo/. The volume is real image data; every finding is SIMULATED
 * (hand-placed for the demo). No AI model runs on CBCT yet.
 *
 * Volume layout: uint8, x fastest, then y, then z (index = x + nx * (y + ny * z)).
 *   x increases toward the patient's LEFT, y toward POSTERIOR, z toward SUPERIOR (LPS).
 * All positions in this file are voxel indices [x, y, z] in that grid.
 */
import { FINDING_KINDS, diseaseKind, type FindingKind, type FindingKindKey } from "../../lib/findingStyle";
import { useEffect, useState } from "react";

export const ASSET_BASE = "/cbct-demo";

export type Vec3 = [number, number, number];
export type Plane = "axial" | "coronal" | "sagittal";

export interface CbctMeta {
  dims: Vec3;
  spacing: Vec3; // mm per voxel along x, y, z
  volume: string; // file name of the raw uint8 volume
  window: { bone: [number, number]; soft: [number, number] }; // [low, high] on the uint8 scale
  source: string; // where the sample came from
  licence: string;
  study: { label: string; acquired: string; field_of_view: string };
  panoramic: { image: string; width: number; height: number; mm_per_px: number };
  mesh: { file: string; vertices: number; triangles: number; iso: number };
  teeth_mesh?: { file: string; vertices: number; triangles: number; iso: number };
  nerve_canals: { side: "right" | "left"; points: Vec3[]; pano: [number, number][] }[];
  default_cursor: Vec3;
}

export type Severity = "high" | "moderate" | "low";

export interface CbctFinding {
  id: string;
  title: string; // e.g. "Periapical lesion"
  tooth: string; // FDI, e.g. "36"
  region: string; // e.g. "Lower left first molar, mesial root"
  severity: Severity;
  /** Colour category, a key of FINDING_KINDS. Older asset builds lack it; see `cbctKind`. */
  category?: FindingKindKey;
  confidence: number; // simulated score shown to illustrate the UI
  center: Vec3; // voxel index
  radius_mm: number;
  pano: [number, number]; // position on the panoramic reconstruction (px)
  measurements: { label: string; value: string }[];
  explanation: string; // plain-language "what am I looking at"
  where_to_look: string; // reading tip: which plane shows it best and why
  suggested_action: string;
  treatment_category: string;
  drugs: { drug_name: string; indication_type: "active_infection" | "pre_procedure_prophylaxis" | "pain_management"; dosage: string; frequency: string; when: string }[];
}

export interface ChecklistItem {
  id: string;
  label: string;
  hint: string;
  finding_ids: string[]; // findings that live in this region
  goto: Vec3;
}

export interface CbctStudy {
  meta: CbctMeta;
  volume: Uint8Array;
  findings: CbctFinding[];
  checklist: ChecklistItem[];
}

async function fetchOk(path: string): Promise<Response> {
  const r = await fetch(`${ASSET_BASE}/${path}`);
  if (!r.ok) throw new Error(`Could not load ${path} (HTTP ${r.status}). Run scripts/cbct_demo/build_assets.py first.`);
  return r;
}

export async function loadStudy(onProgress?: (fraction: number) => void): Promise<CbctStudy> {
  const meta = (await (await fetchOk("meta.json")).json()) as CbctMeta;
  const { findings, checklist } = (await (await fetchOk("findings.json")).json()) as Pick<CbctStudy, "findings" | "checklist">;
  const r = await fetchOk(meta.volume);
  const expected = meta.dims[0] * meta.dims[1] * meta.dims[2];
  const volume = new Uint8Array(expected);
  const reader = r.body?.getReader();
  if (!reader) {
    volume.set(new Uint8Array(await r.arrayBuffer()));
  } else {
    let offset = 0;
    for (;;) {
      const { done, value } = await reader.read();
      if (done) break;
      volume.set(value, offset);
      offset += value.length;
      onProgress?.(offset / expected);
    }
    if (offset !== expected) throw new Error(`Volume is ${offset} bytes, expected ${expected}`);
  }
  return { meta, volume, findings, checklist };
}

export function useStudy() {
  const [state, setState] = useState<{ study?: CbctStudy; error?: Error; progress: number }>({ progress: 0 });
  useEffect(() => {
    let alive = true;
    loadStudy((p) => alive && setState((s) => ({ ...s, progress: p })))
      .then((study) => alive && setState({ study, progress: 1 }))
      .catch((error: Error) => alive && setState({ error, progress: 0 }));
    return () => { alive = false; };
  }, []);
  return state;
}

/** Which axes a plane shows: [column axis, row axis, slice axis]. Rows run top to bottom. */
export const PLANE_AXES: Record<Plane, [number, number, number]> = {
  axial: [0, 1, 2], // columns x (patient right on screen left), rows y (anterior at top)
  coronal: [0, 2, 1], // columns x, rows z (drawn superior at top)
  sagittal: [1, 2, 0], // columns y (anterior on screen left), rows z (superior at top)
};

/** Rows are drawn top-down; z must be flipped so superior is at the top. */
export const FLIP_ROWS: Record<Plane, boolean> = { axial: false, coronal: true, sagittal: true };

/** Extract one slice as uint8 values, row-major (rows top to bottom as drawn). */
export function extractSlice(study: CbctStudy, plane: Plane, index: number): { data: Uint8Array; cols: number; rows: number } {
  const [nx, ny, nz] = study.meta.dims;
  const v = study.volume;
  if (plane === "axial") {
    const z = clamp(index, 0, nz - 1);
    return { data: v.subarray(nx * ny * z, nx * ny * (z + 1)), cols: nx, rows: ny };
  }
  if (plane === "coronal") {
    const y = clamp(index, 0, ny - 1);
    const out = new Uint8Array(nx * nz);
    for (let r = 0; r < nz; r++) {
      const z = nz - 1 - r;
      const base = nx * (y + ny * z);
      out.set(v.subarray(base, base + nx), r * nx);
    }
    return { data: out, cols: nx, rows: nz };
  }
  const x = clamp(index, 0, nx - 1);
  const out = new Uint8Array(ny * nz);
  for (let r = 0; r < nz; r++) {
    const z = nz - 1 - r;
    for (let y = 0; y < ny; y++) out[r * ny + y] = v[x + nx * (y + ny * z)];
  }
  return { data: out, cols: ny, rows: nz };
}

/** Screen position (column, row) of a voxel on a plane, matching extractSlice. */
export function toPlane(meta: CbctMeta, plane: Plane, p: Vec3): [number, number] {
  const [c, r] = PLANE_AXES[plane];
  const row = FLIP_ROWS[plane] ? meta.dims[r] - 1 - p[r] : p[r];
  return [p[c], row];
}

/** Voxel for a (column, row) click on a plane, keeping the slice coordinate of `at`. */
export function fromPlane(meta: CbctMeta, plane: Plane, col: number, row: number, at: Vec3): Vec3 {
  const [c, r] = PLANE_AXES[plane];
  const out: Vec3 = [...at];
  out[c] = clamp(Math.round(col), 0, meta.dims[c] - 1);
  out[r] = clamp(Math.round(FLIP_ROWS[plane] ? meta.dims[r] - 1 - row : row), 0, meta.dims[r] - 1);
  return out;
}

export const clamp = (n: number, lo: number, hi: number) => Math.min(hi, Math.max(lo, n));

const KIND_BY_ID_PREFIX: [string, FindingKindKey][] = [["rct", "periapical"], ["ian", "canal"], ["sinus", "sinus"], ["artefact", "artefact"]];

/** The finding's colour kind, the same palette as the panoramic, so a colour means one thing everywhere. */
export function cbctKind(f: Pick<CbctFinding, "id" | "category">): FindingKind {
  const key = f.category ?? KIND_BY_ID_PREFIX.find(([prefix]) => f.id.startsWith(prefix))?.[1];
  return key && key in FINDING_KINDS ? FINDING_KINDS[key] : diseaseKind("");
}
export const findingColor = (f: Pick<CbctFinding, "id" | "category">) => cbctKind(f).color;
export const CANAL_COLOR = FINDING_KINDS.canal.color;
export const SEVERITY_LABEL: Record<Severity, string> = { high: "Needs attention", moderate: "Review", low: "Note" };
