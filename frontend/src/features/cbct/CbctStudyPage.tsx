import { useEffect, useMemo, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { api } from "../../lib/api";
import type { Patient } from "../../lib/types";
import { Badge, Button, Card, ErrorNote, Spinner } from "../../components/common/ui";
import { SafetyBadge } from "../../components/common/badges";
import { WarningList } from "../treatment-plan/WarningList";
import { FINDING_KINDS } from "../../lib/findingStyle";
import { cbctKind, findingColor, SEVERITY_LABEL, useStudy, type CbctFinding, type CbctStudy, type Plane, type Vec3 } from "./cbctData";
import { SliceView, ViewerButton } from "./SliceView";
import { Volume3D } from "./Volume3D";
import { PanoramicView } from "./PanoramicView";

type Verdict = "pending" | "confirmed" | "rejected";
const TABS = [["read", "1. Guided reading"], ["report", "2. Report"], ["plan", "3. Treatment plan"]] as const;
type Tab = (typeof TABS)[number][0];

/** Concept preview of CBCT support: real sample volume, simulated findings, real safety checks. */
export function CbctStudyPage() {
  const { patientId = "" } = useParams();
  const patient = useQuery({ queryKey: ["patient", patientId], queryFn: () => api.getPatient(patientId) });
  const { study, error, progress } = useStudy();
  const [processed, setProcessed] = useState(false);
  const [tab, setTab] = useState<Tab>("read");
  const [verdicts, setVerdicts] = useState<Record<string, Verdict>>({});

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
        <Link to={`/patients/${patientId}`} className="text-sm text-brand-700 hover:underline">
          ← {patient.data ? `${patient.data.first_name} ${patient.data.last_name}` : "Patient"}
        </Link>
        <span className="text-sm text-slate-500">CBCT study{study ? ` · ${study.meta.study.field_of_view}` : ""}</span>
      </div>
      <ConceptBanner />
      <ErrorNote error={error} />
      {!study && !error && <Spinner label={`Loading CBCT volume… ${Math.round(progress * 100)}%`} />}
      {study && !processed && <ProcessingSteps study={study} onDone={() => setProcessed(true)} />}
      {study && processed && (
        <>
          <nav className="flex flex-wrap gap-2 border-b border-brand-100 pb-2">
            {TABS.map(([id, label]) => (
              <button key={id} type="button" onClick={() => setTab(id)}
                className={`rounded-full px-4 py-1.5 text-sm font-semibold ${tab === id ? "bg-brand-600 text-white" : "bg-white text-ink ring-1 ring-brand-200 hover:bg-brand-50"}`}>
                {label}
              </button>
            ))}
          </nav>
          {tab === "read" && <ReadingTab study={study} verdicts={verdicts} setVerdict={(id, v) => setVerdicts((s) => ({ ...s, [id]: v }))} />}
          {tab === "report" && <ReportTab study={study} verdicts={verdicts} patient={patient.data} />}
          {tab === "plan" && <PlanTab study={study} verdicts={verdicts} patient={patient.data} onGoRead={() => setTab("read")} />}
        </>
      )}
    </div>
  );
}

function ConceptBanner() {
  return (
    <p className="rounded-xl bg-amber-50 px-4 py-2.5 text-sm text-amber-900 ring-1 ring-amber-200">
      <strong>Concept preview.</strong> The scan is a real public sample CBCT, but <strong>every finding is simulated</strong> to show the
      workflow; no AI model analyses CBCT yet. The drug safety checks in the plan are the real ones used for X-rays.
    </p>
  );
}

const STEPS = [
  "Reorienting the volume to the occlusal plane",
  "Reconstructing a panoramic view along the dental arch",
  "Numbering teeth (FDI) in 3D",
  "Tracing the inferior alveolar nerve canals",
  "Checking roots, bone and sinuses region by region",
];

/** The analysis pipeline we intend to build, played as an animation. Clearly marked as simulated. */
function ProcessingSteps({ study, onDone }: { study: CbctStudy; onDone: () => void }) {
  const [done, setDone] = useState(0);
  useEffect(() => {
    if (done >= STEPS.length) { const t = setTimeout(onDone, 500); return () => clearTimeout(t); }
    const t = setTimeout(() => setDone((d) => d + 1), 650);
    return () => clearTimeout(t);
  }, [done, onDone]);
  return (
    <Card className="mx-auto max-w-xl p-6">
      <h2 className="title text-lg">Preparing the CBCT for reading</h2>
      <p className="mt-1 text-xs text-slate-500">
        {study.meta.dims.join(" × ")} voxels · {study.meta.spacing.map((s) => s.toFixed(2)).join(" × ")} mm · simulated pipeline
      </p>
      <ol className="mt-4 space-y-2 text-sm">
        {STEPS.map((s, i) => (
          <li key={s} className="flex items-center gap-2">
            <span className={`grid h-5 w-5 place-items-center rounded-full text-[11px] font-bold ${i < done ? "bg-emerald-600 text-white" : i === done ? "animate-pulse bg-brand-100 text-brand-700" : "bg-slate-100 text-slate-400"}`}>
              {i < done ? "✓" : i + 1}
            </span>
            <span className={i <= done ? "text-ink" : "text-slate-400"}>{s}</span>
          </li>
        ))}
      </ol>
      <Button variant="ghost" className="mt-4" onClick={onDone}>Skip</Button>
    </Card>
  );
}

// ---------------------------------------------------------------- reading

function ReadingTab({ study, verdicts, setVerdict }: { study: CbctStudy; verdicts: Record<string, Verdict>; setVerdict: (id: string, v: Verdict) => void }) {
  const { meta, findings, checklist } = study;
  const [cursor, setCursor] = useState<Vec3>(meta.default_cursor);
  const [selected, setSelected] = useState<string | null>(null);
  const [win, setWin] = useState<"bone" | "soft">("bone");
  const [showFindings, setShowFindings] = useState(true);
  const [showCanal, setShowCanal] = useState(true);
  const [reviewed, setReviewed] = useState<Record<string, boolean>>({});
  const visible = useMemo(() => findings.filter((f) => verdicts[f.id] !== "rejected"), [findings, verdicts]);

  const select = (id: string) => {
    const f = findings.find((x) => x.id === id);
    if (!f) return;
    setSelected(id);
    setCursor(f.center);
    requestAnimationFrame(() => document.getElementById(`cbct-finding-${id}`)?.scrollIntoView?.({ behavior: "smooth", block: "nearest" }));
  };

  const views: Plane[] = ["axial", "coronal", "sagittal"];
  const common = { study, cursor, onCursor: setCursor, window: meta.window[win], findings: visible, selectedId: selected, onSelect: select, showCanal, showFindings };

  return (
    <div className="grid gap-4 xl:grid-cols-[minmax(0,1fr)_380px]">
      <div className="space-y-3">
        <div className="flex flex-wrap items-center gap-2 rounded-xl bg-ink px-3 py-2 text-xs text-white">
          <span className="text-white/60">Window</span>
          <ViewerButton label="Bone window" active={win === "bone"} onClick={() => setWin("bone")}>Bone</ViewerButton>
          <ViewerButton label="Soft-tissue window" active={win === "soft"} onClick={() => setWin("soft")}>Soft tissue</ViewerButton>
          <span className="ml-2 text-white/60">Show</span>
          <ViewerButton label="Toggle findings" active={showFindings} onClick={() => setShowFindings((v) => !v)}>Findings</ViewerButton>
          <ViewerButton label="Toggle nerve canal" active={showCanal} onClick={() => setShowCanal((v) => !v)}>Nerve canal</ViewerButton>
          <span className="ml-auto flex items-center gap-1.5">
            {/* Same colours as the panoramic: the colour is the kind of finding, not its urgency. */}
            {[...new Map([...findings.map(cbctKind), FINDING_KINDS.canal].map((k) => [k.code, k])).values()].map((k, i) => (
              <span key={k.code} className={`inline-flex items-center gap-1.5 ${i ? "ml-2" : ""}`}>
                <span className="h-2.5 w-2.5 rounded-full" style={{ background: k.color }} /> {k.label.toLowerCase()}
              </span>
            ))}
          </span>
        </div>
        <div className="grid h-[min(78vh,760px)] grid-cols-2 grid-rows-2 gap-2">
          {views.map((p) => <SliceView key={p} plane={p} {...common} />)}
          <Volume3D meta={meta} findings={showFindings ? visible : []} selectedId={selected} onSelect={select} cursor={cursor} showCanal={showCanal} />
        </div>
        <PanoramicView meta={meta} findings={showFindings ? visible : []} selectedId={selected} onSelect={select} showCanal={showCanal} />
        <p className="text-xs text-slate-500">
          Scroll on a view to move through slices; click to move the crosshair. Source: {meta.source} ({meta.licence}).
        </p>
      </div>

      <aside className="space-y-4">
        <Card className="p-4">
          <h2 className="font-semibold">Reading checklist</h2>
          <p className="mt-0.5 text-xs text-slate-500">A systematic order so nothing is missed. Click a step to jump there.</p>
          <ol className="mt-3 space-y-1.5">
            {checklist.map((c, i) => {
              const n = c.finding_ids.filter((id) => verdicts[id] !== "rejected").length;
              return (
                <li key={c.id}>
                  <div className={`flex items-start gap-2 rounded-lg px-2 py-1.5 ${reviewed[c.id] ? "bg-emerald-50" : "hover:bg-brand-50"}`}>
                    <input type="checkbox" aria-label={`Mark "${c.label}" reviewed`} checked={!!reviewed[c.id]} onChange={(e) => setReviewed((s) => ({ ...s, [c.id]: e.target.checked }))} className="mt-1" />
                    <button type="button" className="flex-1 text-left" onClick={() => { setCursor(c.goto); if (c.finding_ids[0]) select(c.finding_ids[0]); }}>
                      <span className="text-sm font-medium">{i + 1}. {c.label}</span>
                      {n > 0 && <Badge tone="rose">{n} finding{n > 1 ? "s" : ""}</Badge>}
                      <span className="block text-xs text-slate-500">{c.hint}</span>
                    </button>
                  </div>
                </li>
              );
            })}
          </ol>
          <p className="mt-2 text-xs text-slate-500">{Object.values(reviewed).filter(Boolean).length} of {checklist.length} regions reviewed</p>
        </Card>

        <div className="space-y-3">
          <h2 className="font-semibold">Findings to review ({findings.length})</h2>
          {findings.map((f) => (
            <FindingCard key={f.id} f={f} selected={f.id === selected} verdict={verdicts[f.id] ?? "pending"} onSelect={() => select(f.id)} onVerdict={(v) => setVerdict(f.id, v)} />
          ))}
        </div>
      </aside>
    </div>
  );
}

function FindingCard({ f, selected, verdict, onSelect, onVerdict }: { f: CbctFinding; selected: boolean; verdict: Verdict; onSelect: () => void; onVerdict: (v: Verdict) => void }) {
  return (
    <Card className={`p-3 ${selected ? "ring-2 ring-brand-600" : ""} ${verdict === "rejected" ? "opacity-60" : ""}`}>
      <div id={`cbct-finding-${f.id}`} className="flex flex-wrap items-center gap-2">
        <span className="h-3 w-3 rounded-full" style={{ background: findingColor(f) }} />
        <button type="button" onClick={onSelect} className="text-left font-semibold hover:underline">Tooth {f.tooth} · {f.title}</button>
        <span className="ml-auto text-xs text-slate-500" title="Simulated score for the demo">sim. {Math.round(f.confidence * 100)}%</span>
      </div>
      <p className="mt-0.5 text-xs text-slate-500">{f.region} · {SEVERITY_LABEL[f.severity]}</p>
      {f.measurements.length > 0 && (
        <dl className="mt-2 grid grid-cols-2 gap-x-3 gap-y-1 text-xs">
          {f.measurements.map((m) => (
            <div key={m.label}><dt className="text-slate-500">{m.label}</dt><dd className="font-semibold tabular-nums">{m.value}</dd></div>
          ))}
        </dl>
      )}
      <details className="mt-2 text-sm" open={selected}>
        <summary className="cursor-pointer text-xs font-semibold text-brand-700">What am I looking at?</summary>
        <p className="mt-1 text-slate-700">{f.explanation}</p>
        <p className="mt-1.5 text-xs text-slate-600"><strong>Where to look:</strong> {f.where_to_look}</p>
        <p className="mt-1.5 text-xs text-slate-600"><strong>Suggested next step:</strong> {f.suggested_action}</p>
      </details>
      <div className="mt-2.5 flex flex-wrap items-center gap-2">
        {verdict === "pending" ? (
          <>
            <Button variant="success" onClick={() => onVerdict("confirmed")}>Confirm</Button>
            <Button variant="secondary" onClick={() => onVerdict("rejected")}>Reject</Button>
            <Button variant="ghost" onClick={onSelect}>Show in scan</Button>
          </>
        ) : (
          <>
            <Badge tone={verdict === "confirmed" ? "emerald" : "slate"}>{verdict === "confirmed" ? "Confirmed by dentist" : "Rejected"}</Badge>
            <Button variant="ghost" onClick={() => onVerdict("pending")}>Undo</Button>
          </>
        )}
      </div>
    </Card>
  );
}

// ---------------------------------------------------------------- report

function ReportTab({ study, verdicts, patient }: { study: CbctStudy; verdicts: Record<string, Verdict>; patient?: Patient }) {
  const confirmed = study.findings.filter((f) => verdicts[f.id] === "confirmed");
  const pending = study.findings.filter((f) => !verdicts[f.id] || verdicts[f.id] === "pending");
  return (
    <Card className="mx-auto max-w-3xl p-6 print:ring-0">
      <div className="flex flex-wrap items-baseline gap-2">
        <h2 className="title text-xl">CBCT radiology report</h2>
        <Badge tone="amber">Draft · concept preview</Badge>
        <Button variant="secondary" className="ml-auto print:hidden" onClick={() => globalThis.print()}>Print</Button>
      </div>
      <p className="mt-1 text-sm text-slate-600">
        {patient ? `${patient.first_name} ${patient.last_name} · ` : ""}{study.meta.study.label} · {study.meta.study.field_of_view}
      </p>
      {pending.length > 0 && (
        <p className="mt-3 rounded-lg bg-amber-50 px-3 py-2 text-sm text-amber-900 ring-1 ring-amber-200">
          {pending.length} finding(s) still need your review. Only confirmed findings appear in the report.
        </p>
      )}
      <h3 className="mt-5 font-semibold">Findings</h3>
      {confirmed.length === 0 ? (
        <p className="mt-1 text-sm text-slate-500">No confirmed findings yet.</p>
      ) : (
        <ol className="mt-2 list-decimal space-y-3 pl-5 text-sm">
          {confirmed.map((f) => (
            <li key={f.id}>
              <strong>Tooth {f.tooth}: {f.title}.</strong> {f.region}.
              {f.measurements.length > 0 && <> {f.measurements.map((m) => `${m.label}: ${m.value}`).join("; ")}.</>}
              <span className="block text-slate-600">Recommendation: {f.suggested_action}</span>
            </li>
          ))}
        </ol>
      )}
      <h3 className="mt-5 font-semibold">Regions reviewed</h3>
      <ul className="mt-1 list-disc pl-5 text-sm text-slate-700">
        {study.checklist.map((c) => <li key={c.id}>{c.label}{c.finding_ids.some((id) => verdicts[id] === "confirmed") ? ": see findings above" : ": no confirmed abnormality"}</li>)}
      </ul>
      <p className="mt-5 text-xs text-slate-500">
        Prepared with DentalAI decision support. Findings were proposed by software and confirmed by the dentist. In this preview the
        proposed findings are simulated.
      </p>
    </Card>
  );
}

// ---------------------------------------------------------------- plan

function PlanTab({ study, verdicts, patient, onGoRead }: { study: CbctStudy; verdicts: Record<string, Verdict>; patient?: Patient; onGoRead: () => void }) {
  const confirmed = study.findings.filter((f) => verdicts[f.id] === "confirmed");
  if (!confirmed.length) {
    return (
      <Card className="p-6 text-center text-sm text-slate-600">
        Confirm at least one finding in the guided reading to build a plan.
        <div className="mt-3"><Button onClick={onGoRead}>Go to guided reading</Button></div>
      </Card>
    );
  }
  return (
    <div className="space-y-3">
      <p className="text-sm text-slate-600">
        Each drug below is checked live against {patient ? `${patient.first_name}'s` : "the patient's"} allergies, medications, conditions, age and
        weight by the same safety rules used for panoramic X-rays.
      </p>
      {confirmed.map((f) => (
        <Card key={f.id} className="p-4">
          <div className="flex flex-wrap items-center gap-2">
            <span className="h-3 w-3 rounded-full" style={{ background: findingColor(f) }} />
            <h3 className="font-semibold">Tooth {f.tooth} · {f.title}</h3>
            <Badge tone="violet">{f.treatment_category}</Badge>
          </div>
          <p className="mt-1 text-sm text-slate-700">{f.suggested_action}</p>
          {f.drugs.length > 0 && (
            <ul className="mt-3 space-y-2">
              {f.drugs.map((d) => <DrugCheck key={d.drug_name + d.indication_type} patientId={patient?.id} drug={d} />)}
            </ul>
          )}
        </Card>
      ))}
    </div>
  );
}

function DrugCheck({ patientId, drug }: { patientId?: string; drug: CbctFinding["drugs"][number] }) {
  const check = useQuery({
    queryKey: ["cbct-check", patientId, drug],
    queryFn: () => api.checkPrescription({ patient_id: patientId!, drug_name: drug.drug_name, indication_type: drug.indication_type, dosage: drug.dosage, frequency: drug.frequency }),
    enabled: !!patientId,
  });
  return (
    <li className="rounded-xl bg-brand-50/60 p-3 text-sm ring-1 ring-brand-100">
      <div className="flex flex-wrap items-center gap-2">
        <strong>{drug.drug_name}</strong>
        <span className="text-slate-600">{drug.dosage}, {drug.frequency}</span>
        <span className="text-xs text-slate-500">({drug.when})</span>
        <span className="ml-auto">{check.isLoading ? <span className="text-xs text-slate-500">Checking…</span> : check.data && <SafetyBadge status={check.data.status} />}</span>
      </div>
      <ErrorNote error={check.error} />
      {check.data && check.data.warnings.length > 0 && <div className="mt-2"><WarningList warnings={check.data.warnings} /></div>}
    </li>
  );
}
