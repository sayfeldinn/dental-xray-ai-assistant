import { useEffect, useMemo, useRef, useState } from "react";
import {
  PLANE_AXES, SEVERITY_COLOR, clamp, extractSlice, fromPlane, toPlane,
  type CbctFinding, type CbctStudy, type Plane, type Vec3,
} from "./cbctData";

const PLANE_NAME: Record<Plane, string> = { axial: "Axial", coronal: "Coronal", sagittal: "Sagittal" };
const PLANE_COLOR: Record<Plane, string> = { axial: "#38bdf8", coronal: "#a3e635", sagittal: "#f472b6" };
// Orientation letters at [left, right, top, bottom] of each view.
const ORIENT: Record<Plane, [string, string, string, string]> = {
  axial: ["R", "L", "A", "P"],
  coronal: ["R", "L", "S", "I"],
  sagittal: ["A", "P", "S", "I"],
};

export interface SliceViewProps {
  study: CbctStudy;
  plane: Plane;
  cursor: Vec3;
  onCursor: (p: Vec3) => void;
  window: [number, number];
  findings: CbctFinding[];
  selectedId: string | null;
  onSelect: (id: string) => void;
  showCanal: boolean;
  showFindings: boolean;
}

/** One plane of the CBCT with linked crosshair. Click to move the crosshair, scroll to change slice. */
export function SliceView({ study, plane, cursor, onCursor, window: win, findings, selectedId, onSelect, showCanal, showFindings }: SliceViewProps) {
  const { meta } = study;
  const wrapRef = useRef<HTMLDivElement>(null);
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const [size, setSize] = useState({ w: 300, h: 300 });
  const [zoom, setZoom] = useState(1);
  const [col, row, sliceAxis] = PLANE_AXES[plane];
  const index = cursor[sliceAxis];

  // Slice pixels, windowed into an offscreen canvas (only when the slice or window changes).
  const image = useMemo(() => {
    const { data, cols, rows } = extractSlice(study, plane, index);
    const off = document.createElement("canvas");
    off.width = cols;
    off.height = rows;
    const ctx = off.getContext("2d");
    if (!ctx) return off;
    const img = ctx.createImageData(cols, rows);
    const [lo, hi] = win;
    const span = Math.max(1, hi - lo);
    const lut = new Uint8ClampedArray(256);
    for (let i = 0; i < 256; i++) lut[i] = ((i - lo) / span) * 255;
    for (let i = 0; i < data.length; i++) {
      const g = lut[data[i]];
      img.data[i * 4] = g;
      img.data[i * 4 + 1] = g;
      img.data[i * 4 + 2] = g;
      img.data[i * 4 + 3] = 255;
    }
    ctx.putImageData(img, 0, 0);
    return off;
  }, [study, plane, index, win]);

  useEffect(() => {
    const el = wrapRef.current;
    if (!el || typeof ResizeObserver === "undefined") return;
    const ro = new ResizeObserver(([e]) => setSize({ w: e.contentRect.width, h: e.contentRect.height }));
    ro.observe(el);
    return () => ro.disconnect();
  }, []);

  // Geometry: fit the slice (in mm) into the box, then apply zoom around the crosshair.
  const mmW = meta.dims[col] * meta.spacing[col];
  const mmH = meta.dims[row] * meta.spacing[row];
  const scale = Math.min(size.w / mmW, size.h / mmH) * zoom; // css px per mm
  const [cc, cr] = toPlane(meta, plane, cursor);
  const sx = meta.spacing[col] * scale; // css px per column
  const sy = meta.spacing[row] * scale; // css px per row
  const centreX = zoom === 1 ? meta.dims[col] / 2 : cc + 0.5;
  const centreY = zoom === 1 ? meta.dims[row] / 2 : cr + 0.5;
  const ox = size.w / 2 - centreX * sx;
  const oy = size.h / 2 - centreY * sy;

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const dpr = globalThis.devicePixelRatio || 1;
    canvas.width = Math.round(size.w * dpr);
    canvas.height = Math.round(size.h * dpr);
    const ctx = canvas.getContext("2d");
    if (!ctx) return;
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.fillStyle = "#000";
    ctx.fillRect(0, 0, size.w, size.h);
    ctx.imageSmoothingEnabled = true;
    ctx.drawImage(image, ox, oy, image.width * sx, image.height * sy);

    const px = (p: Vec3): [number, number] => {
      const [c, r] = toPlane(meta, plane, p);
      return [ox + (c + 0.5) * sx, oy + (r + 0.5) * sy];
    };
    const sliceMm = (p: Vec3) => (p[sliceAxis] - index) * meta.spacing[sliceAxis];

    // Nerve canal: the part of the path that crosses this slice.
    if (showCanal) {
      for (const canal of meta.nerve_canals) {
        ctx.fillStyle = "rgba(250, 204, 21, 0.9)";
        ctx.strokeStyle = "rgba(250, 204, 21, 0.9)";
        ctx.lineWidth = 2;
        if (plane === "axial") {
          for (const p of canal.points) if (Math.abs(sliceMm(p)) < 1.2) { const [x, y] = px(p); ctx.beginPath(); ctx.arc(x, y, Math.max(2.5, 1.4 * scale), 0, Math.PI * 2); ctx.fill(); }
        } else {
          // In coronal/sagittal draw the run of the canal near this slice as a line.
          ctx.beginPath();
          let drawing = false;
          for (const p of canal.points) {
            const near = Math.abs(sliceMm(p)) < (plane === "sagittal" ? 4 : 1.5);
            const [x, y] = px(p);
            if (near) { if (drawing) ctx.lineTo(x, y); else ctx.moveTo(x, y); drawing = true; } else drawing = false;
          }
          ctx.stroke();
        }
      }
    }

    // Findings: a circle wherever the finding's sphere cuts this slice.
    if (showFindings) {
      ctx.font = "600 11px Archivo, system-ui, sans-serif";
      for (const f of findings) {
        const d = Math.abs(sliceMm(f.center));
        if (d >= f.radius_mm) continue;
        const rMm = Math.sqrt(f.radius_mm ** 2 - d ** 2);
        const [x, y] = px(f.center);
        const sel = f.id === selectedId;
        ctx.strokeStyle = SEVERITY_COLOR[f.severity];
        ctx.lineWidth = sel ? 3 : 2;
        ctx.setLineDash(sel ? [] : [5, 3]);
        ctx.beginPath();
        ctx.ellipse(x, y, rMm * scale, rMm * scale, 0, 0, Math.PI * 2);
        ctx.stroke();
        ctx.setLineDash([]);
        const label = `${f.tooth} · ${f.title}`;
        const tw = ctx.measureText(label).width;
        const lx = clamp(x - tw / 2 - 4, 2, size.w - tw - 10);
        const ly = clamp(y - rMm * scale - 20, 2, size.h - 18);
        ctx.fillStyle = "rgba(0,0,0,0.7)";
        ctx.fillRect(lx, ly, tw + 8, 16);
        ctx.fillStyle = SEVERITY_COLOR[f.severity];
        ctx.fillText(label, lx + 4, ly + 12);
      }
    }

    // Crosshair: the other two planes' positions.
    const [x, y] = px(cursor);
    const others = (["axial", "coronal", "sagittal"] as Plane[]).filter((p) => p !== plane);
    for (const other of others) {
      const axis = PLANE_AXES[other][2];
      ctx.strokeStyle = PLANE_COLOR[other];
      ctx.globalAlpha = 0.55;
      ctx.lineWidth = 1;
      ctx.beginPath();
      if (axis === col) { ctx.moveTo(x, 0); ctx.lineTo(x, size.h); } else { ctx.moveTo(0, y); ctx.lineTo(size.w, y); }
      ctx.stroke();
      ctx.globalAlpha = 1;
    }

    // Orientation letters.
    const [l, r, t, b] = ORIENT[plane];
    ctx.fillStyle = "rgba(255,255,255,0.75)";
    ctx.font = "600 12px Archivo, system-ui, sans-serif";
    ctx.fillText(l, 6, size.h / 2);
    ctx.fillText(r, size.w - 14, size.h / 2);
    ctx.fillText(t, size.w / 2 - 4, 30);
    ctx.fillText(b, size.w / 2 - 4, size.h - 8);
  }, [image, size, ox, oy, sx, sy, scale, cursor, findings, selectedId, showCanal, showFindings, meta, plane, index, col, sliceAxis]);

  const pick = (e: React.MouseEvent<HTMLCanvasElement>) => {
    const rect = e.currentTarget.getBoundingClientRect();
    const c = (e.clientX - rect.left - ox) / sx - 0.5;
    const r = (e.clientY - rect.top - oy) / sy - 0.5;
    const p = fromPlane(meta, plane, c, r, cursor);
    // Clicking inside a finding selects it.
    if (showFindings) {
      const hit = findings.find((f) => {
        const d = [0, 1, 2].map((a) => (p[a] - f.center[a]) * meta.spacing[a]);
        d[sliceAxis] = (index - f.center[sliceAxis]) * meta.spacing[sliceAxis];
        return Math.hypot(...d) < f.radius_mm;
      });
      if (hit) onSelect(hit.id);
    }
    onCursor(p);
  };

  const step = (delta: number) => {
    const next: Vec3 = [...cursor];
    next[sliceAxis] = clamp(index + delta, 0, meta.dims[sliceAxis] - 1);
    onCursor(next);
  };

  // React's onWheel is passive, so attach a native listener to stop the page scrolling.
  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const onWheel = (e: WheelEvent) => { e.preventDefault(); step(e.deltaY > 0 ? 1 : -1); };
    canvas.addEventListener("wheel", onWheel, { passive: false });
    return () => canvas.removeEventListener("wheel", onWheel);
  });

  const sliceMmPos = (index * meta.spacing[sliceAxis]).toFixed(1);
  return (
    <div className="flex h-full min-h-0 flex-col overflow-hidden rounded-xl bg-black ring-1 ring-white/10">
      <div className="flex items-center gap-2 px-2.5 py-1.5 text-xs text-white/80">
        <span className="h-2 w-2 rounded-full" style={{ background: PLANE_COLOR[plane] }} />
        <span className="font-semibold text-white">{PLANE_NAME[plane]}</span>
        <span className="tabular-nums text-white/50">slice {index + 1}/{meta.dims[sliceAxis]} · {sliceMmPos} mm</span>
        <span className="ml-auto flex items-center gap-1">
          <ViewerButton label={`Previous ${plane} slice`} onClick={() => step(-1)}>‹</ViewerButton>
          <ViewerButton label={`Next ${plane} slice`} onClick={() => step(1)}>›</ViewerButton>
          <ViewerButton label="Zoom out" onClick={() => setZoom((z) => Math.max(1, z / 1.5))}>−</ViewerButton>
          <ViewerButton label="Zoom in" onClick={() => setZoom((z) => Math.min(6, z * 1.5))}>+</ViewerButton>
        </span>
      </div>
      <div ref={wrapRef} className="relative min-h-0 flex-1">
        <canvas ref={canvasRef} onClick={pick} aria-label={`${PLANE_NAME[plane]} CBCT slice`} className="absolute inset-0 h-full w-full cursor-crosshair" />
      </div>
    </div>
  );
}

export function ViewerButton({ label, onClick, children, active }: { label: string; onClick: () => void; children: React.ReactNode; active?: boolean }) {
  return (
    <button type="button" aria-label={label} title={label} onClick={onClick}
      className={`grid h-6 min-w-6 place-items-center rounded-md px-1.5 text-sm leading-none ${active ? "bg-white text-black" : "bg-white/10 text-white hover:bg-white/20"}`}>
      {children}
    </button>
  );
}
