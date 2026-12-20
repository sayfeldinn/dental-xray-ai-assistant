"""Build the CBCT concept-preview assets served at /cbct-demo/ by the frontend.

    python scripts/cbct_demo/build_assets.py <input-volume> [out-dir]

Input: a CBCT volume readable by SimpleITK (the demo uses 3D Slicer's public
"PreDentalSurgery" sample; fetch it with scripts/cbct_demo/fetch_sample.sh).
Output (default frontend/public/cbct-demo/):

    meta.json        dims, spacing, windows, panoramic + mesh info, nerve canals
    volume.u8        uint8 voxels, x fastest, then y, then z (LPS orientation)
    bone.mesh        bone isosurface: [u32 V][u32 T][f32 xyz*V][u32 abc*T], mm
    panoramic.png    panoramic reconstruction along the dental arch
    findings.json    SIMULATED findings + reading checklist (see spec.py)

The image data is real; the findings and canal paths are hand-placed for the demo
(spec.py) and are not the output of any model.
"""

import json
import sys
from pathlib import Path

import numpy as np
import SimpleITK as sitk
from PIL import Image
from scipy import ndimage
from skimage import measure

sys.path.insert(0, str(Path(__file__).parent))
import spec  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]


def load(path: Path) -> tuple[np.ndarray, tuple[float, float, float]]:
    """Read, orient to LPS and crop to the jaws. Returns array[z, y, x] and spacing (x, y, z)."""
    img = sitk.DICOMOrient(sitk.ReadImage(str(path)), "LPS")
    (x0, y0, z0), (x1, y1, z1) = spec.CROP_VOX
    img = sitk.RegionOfInterest(img, [x1 - x0, y1 - y0, z1 - z0], [x0, y0, z0])
    return sitk.GetArrayFromImage(img).astype(np.float32), tuple(
        float(s) for s in img.GetSpacing()
    )


OFFSET = np.array(spec.CROP_VOX[0], dtype=np.float64)


def shift(p):
    """Original-volume voxel [x, y, z] -> cropped-volume voxel."""
    return [float(v) for v in np.asarray(p, dtype=np.float64) - OFFSET]


def shift_xy(p):
    return [float(p[0] - OFFSET[0]), float(p[1] - OFFSET[1])]


def to_uint8(a: np.ndarray) -> tuple[np.ndarray, float, float]:
    lo, hi = np.percentile(a, [spec.LOW_PCT, spec.HIGH_PCT])
    u8 = np.clip((a - lo) / (hi - lo) * 255, 0, 255).astype(np.uint8)
    return u8, float(lo), float(hi)


def bone_mesh(u8: np.ndarray, spacing, iso: int, out: Path) -> dict:
    smooth = ndimage.gaussian_filter(u8.astype(np.float32), 1.0)
    # Keep the largest connected bone components so floating noise is dropped.
    mask = smooth > iso
    labels, n = ndimage.label(mask)
    if n > 1:
        sizes = ndimage.sum(mask, labels, range(1, n + 1))
        keep = np.argsort(sizes)[::-1][: spec.MESH_KEEP_COMPONENTS] + 1
        smooth = np.where(np.isin(labels, keep), smooth, np.minimum(smooth, iso - 1))
    verts, faces, _, _ = measure.marching_cubes(
        smooth, level=iso, spacing=spacing[::-1], step_size=spec.MESH_STEP
    )
    verts = verts[:, ::-1].astype(np.float32)  # (z, y, x) -> (x, y, z) in mm
    faces = faces.astype(np.uint32)
    with open(out, "wb") as fh:
        fh.write(np.array([len(verts), len(faces)], dtype=np.uint32).tobytes())
        fh.write(verts.tobytes())
        fh.write(faces.tobytes())
    return {
        "file": out.name,
        "vertices": int(len(verts)),
        "triangles": int(len(faces)),
        "iso": iso,
    }


def arch_curve(n_samples: int) -> tuple[np.ndarray, np.ndarray]:
    """Dense arch points (x, y in voxels) through the hand-placed control points, plus normals."""
    ctrl = np.array([shift_xy(p) for p in spec.ARCH_CONTROL_XY], dtype=np.float64)
    t = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(ctrl, axis=0), axis=1))])
    from scipy.interpolate import CubicSpline

    cs_x, cs_y = CubicSpline(t, ctrl[:, 0]), CubicSpline(t, ctrl[:, 1])
    ts = np.linspace(0, t[-1], n_samples)
    pts = np.stack([cs_x(ts), cs_y(ts)], axis=1)
    d = np.stack([cs_x(ts, 1), cs_y(ts, 1)], axis=1)
    d /= np.linalg.norm(d, axis=1, keepdims=True)
    normals = np.stack([-d[:, 1], d[:, 0]], axis=1)  # perpendicular in the axial plane
    return pts, normals


def panoramic(u8: np.ndarray, spacing, out: Path) -> tuple[dict, callable]:
    """Average a slab along the arch's normal at every arch point and height."""
    nz, ny, nx = u8.shape
    mm = spacing[0]
    arc_len_vox = int(
        np.sum(np.linalg.norm(np.diff(np.array(spec.ARCH_CONTROL_XY), axis=0), axis=1)) * 1.05
    )
    k = spec.PANO_SCALE
    pts, normals = arch_curve(arc_len_vox * k)
    half = int(spec.PANO_SLAB_MM / 2 / mm)
    offsets = np.arange(-half, half + 1)
    z0, z1 = (int(v - OFFSET[2]) for v in spec.PANO_Z_RANGE)
    z0, z1 = max(0, z0), min(nz, z1)
    zs = np.arange(z0, z1, 1 / k)
    # Sample coordinates [z, y, x] for every (row=z, column=arch point, depth=offset).
    xs = pts[None, :, None, 0] + normals[None, :, None, 0] * offsets[None, None, :]
    ys = pts[None, :, None, 1] + normals[None, :, None, 1] * offsets[None, None, :]
    zz = np.broadcast_to(zs[:, None, None], (len(zs), len(pts), len(offsets)))
    xs = np.broadcast_to(xs, zz.shape)
    ys = np.broadcast_to(ys, zz.shape)
    samples = ndimage.map_coordinates(u8.astype(np.float32), [zz, ys, xs], order=1, mode="nearest")
    img = samples.mean(axis=2)[::-1]  # superior at the top
    lo, hi = np.percentile(img, [1, 99.7])
    img = np.clip((img - lo) / (hi - lo) * 255, 0, 255).astype(np.uint8)
    # Patient right on the left of the image, like a panoramic X-ray.
    if pts[0, 0] > pts[-1, 0]:
        img = img[:, ::-1]
        pts, normals = pts[::-1], normals[::-1]
    Image.fromarray(img).save(out)

    def project(p):
        """Voxel [x, y, z] -> panoramic (u, v) in pixels."""
        i = int(np.argmin(np.hypot(pts[:, 0] - p[0], pts[:, 1] - p[1])))
        return [float(i), float((z1 - p[2]) * k)]

    info = {
        "image": out.name,
        "width": int(img.shape[1]),
        "height": int(img.shape[0]),
        "mm_per_px": mm / k,
    }
    return info, project


def canal_points(side_ctrl) -> np.ndarray:
    from scipy.interpolate import CubicSpline

    c = np.array([shift(p) for p in side_ctrl], dtype=np.float64)
    t = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(c, axis=0), axis=1))])
    cs = [CubicSpline(t, c[:, a]) for a in range(3)]
    ts = np.linspace(0, t[-1], max(20, int(t[-1] * 1.5)))
    return np.stack([f(ts) for f in cs], axis=1)


def main() -> None:
    src = Path(sys.argv[1])
    out = Path(sys.argv[2]) if len(sys.argv) > 2 else ROOT / "frontend/public/cbct-demo"
    out.mkdir(parents=True, exist_ok=True)

    arr, spacing = load(src)
    u8, lo, hi = to_uint8(arr)
    nz, ny, nx = u8.shape
    u8.tofile(out / "volume.u8")
    print(f"volume {nx}x{ny}x{nz} @ {spacing[0]} mm  ({lo:.0f}..{hi:.0f} -> 0..255)")
    print("uint8 percentiles 5/50/90/99:", np.percentile(u8, [5, 50, 90, 99]))

    mesh = bone_mesh(u8, spacing, spec.BONE_ISO, out / "bone.mesh")
    print(f"mesh {mesh['vertices']} vertices, {mesh['triangles']} triangles")
    teeth = bone_mesh(u8, spacing, spec.TEETH_ISO, out / "teeth.mesh")
    print(f"teeth {teeth['vertices']} vertices, {teeth['triangles']} triangles")

    pano, project = panoramic(u8, spacing, out / "panoramic.png")
    print(f"panoramic {pano['width']}x{pano['height']}")

    canals = []
    for side, ctrl in spec.NERVE_CANALS.items():
        pts = canal_points(ctrl)
        canals.append(
            {
                "side": side,
                "points": [[round(float(v), 1) for v in p] for p in pts],
                "pano": [project(p) for p in pts[:: max(1, len(pts) // 60)]],
            }
        )

    def nearest_canal_mm(p):
        best = min(
            np.min(np.linalg.norm((np.array(c["points"]) - np.array(p)) * spacing[0], axis=1))
            for c in canals
        )
        return float(best)

    findings = []
    for f in spec.FINDINGS:
        f = dict(f)
        f["center"] = [round(v) for v in shift(f["center"])]
        f["pano"] = project(f["center"])
        f["measurements"] = [
            {"label": m, "value": v(f, nearest_canal_mm, spacing) if callable(v) else v}
            for m, v in f.get("measurements", [])
        ]
        findings.append(f)

    meta = {
        "dims": [nx, ny, nz],
        "spacing": list(spacing),
        "volume": "volume.u8",
        "window": spec.WINDOWS,
        "source": spec.SOURCE,
        "licence": spec.LICENCE,
        "study": spec.STUDY,
        "panoramic": pano,
        "mesh": mesh,
        "teeth_mesh": teeth,
        "nerve_canals": canals,
        "default_cursor": [round(v) for v in shift(spec.DEFAULT_CURSOR)],
    }
    (out / "meta.json").write_text(json.dumps(meta))
    checklist = [dict(c, goto=[round(v) for v in shift(c["goto"])]) for c in spec.CHECKLIST]
    (out / "findings.json").write_text(
        json.dumps({"findings": findings, "checklist": checklist}, indent=1)
    )
    print(f"wrote {out}")


if __name__ == "__main__":
    main()
