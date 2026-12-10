import { ASSET_BASE, SEVERITY_COLOR, type CbctFinding, type CbctMeta } from "./cbctData";

/** Panoramic image reconstructed from the CBCT along the dental arch, with findings and canals. */
export function PanoramicView({ meta, findings, selectedId, onSelect, showCanal }: {
  meta: CbctMeta; findings: CbctFinding[]; selectedId: string | null; onSelect: (id: string) => void; showCanal: boolean;
}) {
  const { width, height, mm_per_px } = meta.panoramic;
  return (
    <div className="overflow-hidden rounded-xl bg-black ring-1 ring-white/10">
      <div className="flex items-center gap-2 px-2.5 py-1.5 text-xs text-white/80">
        <span className="h-2 w-2 rounded-full bg-violet-300" />
        <span className="font-semibold text-white">Panoramic reconstruction</span>
        <span className="text-white/50">built from the CBCT along the dental arch · patient right on the left</span>
      </div>
      <div className="relative">
        <img src={`${ASSET_BASE}/${meta.panoramic.image}`} alt="Panoramic view reconstructed from the CBCT" className="block w-full" width={width} height={height} />
        <svg viewBox={`0 0 ${width} ${height}`} className="absolute inset-0 h-full w-full" preserveAspectRatio="none">
          {showCanal && meta.nerve_canals.map((c) => (
            <polyline key={c.side} points={c.pano.map(([u, v]) => `${u},${v}`).join(" ")} fill="none" stroke="#facc15" strokeWidth={2} strokeDasharray="6 4" vectorEffect="non-scaling-stroke" />
          ))}
          {findings.map((f) => {
            const r = Math.max(10, f.radius_mm / mm_per_px);
            const sel = f.id === selectedId;
            return (
              <g key={f.id} className="cursor-pointer" onClick={() => onSelect(f.id)}>
                <ellipse cx={f.pano[0]} cy={f.pano[1]} rx={r} ry={r} fill={sel ? `${SEVERITY_COLOR[f.severity]}33` : "transparent"}
                  stroke={SEVERITY_COLOR[f.severity]} strokeWidth={sel ? 3 : 2} strokeDasharray={sel ? undefined : "6 4"} vectorEffect="non-scaling-stroke" />
                <title>{`${f.tooth} · ${f.title}`}</title>
              </g>
            );
          })}
        </svg>
      </div>
    </div>
  );
}
