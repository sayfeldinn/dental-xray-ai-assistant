import { describe, expect, it } from "vitest";
import { CANAL_COLOR, cbctKind, extractSlice, fromPlane, toPlane, type CbctMeta, type CbctStudy, type Plane, type Vec3 } from "./cbctData";

// A 4 x 3 x 2 volume whose value encodes its own coordinate: v = x + 10 y + 100 z.
const dims: Vec3 = [4, 3, 2];
const volume = new Uint8Array(24);
for (let z = 0; z < 2; z++) for (let y = 0; y < 3; y++) for (let x = 0; x < 4; x++) volume[x + 4 * (y + 3 * z)] = x + 10 * y + 100 * z;
const meta = { dims, spacing: [1, 1, 1] } as unknown as CbctMeta;
const study = { meta, volume, findings: [], checklist: [] } as CbctStudy;
const at = (s: { data: Uint8Array; cols: number }, c: number, r: number) => s.data[r * s.cols + c];

describe("CBCT slicing", () => {
  it("axial slice is the z plane with x across and y down", () => {
    const s = extractSlice(study, "axial", 1);
    expect([s.cols, s.rows]).toEqual([4, 3]);
    expect(at(s, 3, 2)).toBe(3 + 20 + 100);
  });

  it("coronal and sagittal draw superior at the top", () => {
    const c = extractSlice(study, "coronal", 2);
    expect([c.cols, c.rows]).toEqual([4, 2]);
    expect(at(c, 1, 0)).toBe(1 + 20 + 100); // top row is z = 1
    const s = extractSlice(study, "sagittal", 3);
    expect([s.cols, s.rows]).toEqual([3, 2]);
    expect(at(s, 2, 1)).toBe(3 + 20); // bottom row is z = 0
  });

  it("toPlane and fromPlane agree with the pixels for every plane", () => {
    const p: Vec3 = [2, 1, 1];
    for (const plane of ["axial", "coronal", "sagittal"] as Plane[]) {
      const index = plane === "axial" ? p[2] : plane === "coronal" ? p[1] : p[0];
      const [c, r] = toPlane(meta, plane, p);
      expect(at(extractSlice(study, plane, index), c, r)).toBe(2 + 10 + 100);
      expect(fromPlane(meta, plane, c, r, p)).toEqual(p);
    }
  });
});

describe("CBCT colours", () => {
  it("use the panoramic palette by kind, from the category or, for older assets, the id", () => {
    expect(cbctKind({ id: "x", category: "periapical" }).code).toBe("PA");
    expect(cbctKind({ id: "ian-37" }).color).toBe(CANAL_COLOR);
    expect(cbctKind({ id: "sinus-r" }).code).toBe("SIN");
    expect(cbctKind({ id: "artefact-46" }).code).toBe("ART");
    expect(cbctKind({ id: "something-new" }).code).toBe("?");
  });
});
