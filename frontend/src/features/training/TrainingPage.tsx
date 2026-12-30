import { useQuery } from "@tanstack/react-query";
import { api } from "../../lib/api";
import { diseaseKind } from "../../lib/findingStyle";
import type { DiseaseAgreement, TrainingSummary } from "../../lib/types";
import { Badge, Card, Empty, ErrorNote, Spinner } from "../../components/common/ui";

const DISEASES = ["Caries", "Deep Caries", "Periapical Lesion", "Impacted"];

const SPLITS: { key: keyof TrainingSummary["splits"]; label: string; note: string }[] = [
  { key: "train", label: "Train", note: "the model learns from these" },
  { key: "val", label: "Validation", note: "checked during training" },
  { key: "test", label: "Locked test", note: "scored on, never trained on" },
];

/** Share of the AI's findings the dentist kept (as-is or corrected); null when there were none. */
export function keptShare(a: DiseaseAgreement): number | null {
  const proposed = a.confirmed + a.modified + a.rejected;
  return proposed ? (a.confirmed + a.modified) / proposed : null;
}

export function TrainingPage() {
  const summary = useQuery({ queryKey: ["training-summary"], queryFn: api.trainingSummary });

  return (
    <div className="space-y-6">
      <div>
        <h1 className="display text-4xl">Training data</h1>
        <p className="mt-1 max-w-2xl text-sm text-ink/70">
          Developers only. Every scan a dentist marks <em>review complete</em> becomes labelled data for the next model,
          if that dentist accepted the terms of use. Counts cover all clinics.
        </p>
      </div>

      {summary.isLoading && <Spinner />}
      <ErrorNote error={summary.error} />
      {summary.data && <Dashboard s={summary.data} />}
    </div>
  );
}

function Dashboard({ s }: { s: TrainingSummary }) {
  const awaiting = s.scans.analyzed ?? 0;
  const heldBack = s.completed_reviews - s.usable;
  const r = s.readiness;

  return (
    <>
      <Card className="p-5">
        <div className="flex flex-wrap items-center gap-3">
          <h2 className="text-lg font-semibold">Ready for a retrain?</h2>
          {r.ready ? <Badge tone="emerald">Enough data</Badge> : <Badge tone="amber">Not enough yet</Badge>}
        </div>
        <div className="mt-4 grid gap-5 sm:grid-cols-2">
          <Meter label="Panoramics to train on" value={r.train_scans} target={r.train_scans_target} />
          <Meter label="Lesions in the locked test set" value={r.test_lesions} target={r.test_lesions_target} />
        </div>
        <p className="mt-4 text-xs text-slate-500">
          Rough targets, not rules: below them a retrain, or a score on your test set, is mostly noise. A new model still has to pass the
          promotion check and a dentist's sign-off before it is used.
        </p>
      </Card>

      <div className="grid gap-3 sm:grid-cols-5">
        <Stat label="Awaiting review" value={awaiting} hint="analysed, not yet completed" />
        <Stat label="Completed reviews" value={s.completed_reviews} />
        <Stat label="Usable for training" value={s.usable} />
        <Stat label="Held back" value={heldBack} />
        <Stat label="Contributing dentists" value={s.contributing_dentists} />
      </div>

      {heldBack > 0 && (
        <Card className="p-5">
          <h2 className="text-lg font-semibold">Why some reviews are held back</h2>
          <ul className="mt-3 space-y-1.5 text-sm">
            {Object.entries(s.excluded).map(([reason, n]) => (
              <li key={reason} className="flex justify-between gap-4 border-b border-brand-50 pb-1.5 last:border-0">
                <span>{sentence(reason)}</span>
                <span className="font-semibold tabular-nums">{n}</span>
              </li>
            ))}
          </ul>
          <p className="mt-3 text-xs text-slate-500">
            A dentist accepts the terms of use on first sign-in. A missed lesion reported by tooth only has to be drawn on the X-ray.
            A scan changed after completion needs <em>review complete</em> again.
          </p>
        </Card>
      )}

      <Card>
        <h2 className="px-5 pt-5 text-lg font-semibold">Labelled lesions by split</h2>
        <p className="px-5 text-xs text-slate-500">Each patient always lands in the same split, so no patient is both trained and tested on.</p>
        <div className="mt-3 overflow-x-auto">
          <table className="w-full text-sm">
            <thead className="border-b border-brand-100 text-left text-xs font-semibold text-ink/55">
              <tr>
                <th className="px-5 py-2">Split</th>
                <th className="px-3 py-2 text-right">Scans</th>
                {DISEASES.map((d) => <th key={d} className="px-3 py-2 text-right"><Disease name={d} /></th>)}
              </tr>
            </thead>
            <tbody>
              {SPLITS.map(({ key, label, note }) => (
                <tr key={key} className="border-b border-brand-50 last:border-0">
                  <td className="px-5 py-2.5"><span className="font-medium">{label}</span> <span className="text-xs text-slate-500">· {note}</span></td>
                  <td className="px-3 py-2.5 text-right tabular-nums">{s.splits[key].scans}</td>
                  {DISEASES.map((d) => <td key={d} className="px-3 py-2.5 text-right tabular-nums">{s.splits[key].labels[d] ?? 0}</td>)}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>

      <Card>
        <h2 className="px-5 pt-5 text-lg font-semibold">How the AI did on the dentists' reviews</h2>
        <p className="px-5 text-xs text-slate-500">Across all completed reviews, usable for training or not. This is where the next model has most to learn.</p>
        {s.completed_reviews === 0 ? (
          <Empty>No completed reviews yet. They appear once dentists mark scans <em>review complete</em>.</Empty>
        ) : (
          <div className="mt-3 overflow-x-auto">
            <table className="w-full text-sm">
              <thead className="border-b border-brand-100 text-left text-xs font-semibold text-ink/55">
                <tr>
                  <th className="px-5 py-2">Finding</th>
                  <th className="px-3 py-2 text-right">Confirmed</th>
                  <th className="px-3 py-2 text-right">Corrected</th>
                  <th className="px-3 py-2 text-right">Rejected</th>
                  <th className="px-3 py-2 text-right">Missed by AI</th>
                  <th className="px-5 py-2">AI findings kept</th>
                </tr>
              </thead>
              <tbody>
                {s.ai_agreement.map((a) => <AgreementRow key={a.disease} a={a} />)}
              </tbody>
            </table>
          </div>
        )}
      </Card>
    </>
  );
}

function AgreementRow({ a }: { a: DiseaseAgreement }) {
  const kept = keptShare(a);
  const color = diseaseKind(a.disease).color;
  return (
    <tr className="border-b border-brand-50 last:border-0">
      <td className="px-5 py-2.5"><Disease name={a.disease} /></td>
      <td className="px-3 py-2.5 text-right tabular-nums">{a.confirmed}</td>
      <td className="px-3 py-2.5 text-right tabular-nums">{a.modified}</td>
      <td className="px-3 py-2.5 text-right tabular-nums">{a.rejected}</td>
      <td className="px-3 py-2.5 text-right tabular-nums">{a.added}</td>
      <td className="px-5 py-2.5">
        {kept === null ? <span className="text-slate-400">none proposed</span> : (
          <div className="flex items-center gap-2">
            <div className="h-2 w-28 overflow-hidden rounded-full bg-slate-100">
              <div className="h-full rounded-full" style={{ width: `${kept * 100}%`, backgroundColor: color }} />
            </div>
            <span className="tabular-nums">{Math.round(kept * 100)}%</span>
          </div>
        )}
      </td>
    </tr>
  );
}

function Disease({ name }: { name: string }) {
  const kind = diseaseKind(name);
  return (
    <span className="inline-flex items-center gap-1.5 whitespace-nowrap">
      <span aria-hidden className="h-2.5 w-2.5 rounded-sm" style={{ backgroundColor: kind.color }} />
      {kind.label === "Other" ? name : kind.label}
      <span className="text-[10px] font-semibold text-slate-400">{kind.code}</span>
    </span>
  );
}

function Meter({ label, value, target }: { label: string; value: number; target: number }) {
  const share = Math.min(1, target ? value / target : 1);
  return (
    <div>
      <div className="flex items-baseline justify-between text-sm">
        <span className="font-medium">{label}</span>
        <span className="tabular-nums text-ink/70"><strong className="text-ink">{value}</strong> / {target}</span>
      </div>
      <div className="mt-1.5 h-2.5 overflow-hidden rounded-full bg-brand-50" role="progressbar" aria-label={label} aria-valuenow={value} aria-valuemin={0} aria-valuemax={target}>
        <div className="h-full rounded-full bg-brand-600" style={{ width: `${share * 100}%` }} />
      </div>
    </div>
  );
}

function Stat({ label, value, hint }: { label: string; value: number; hint?: string }) {
  return (
    <Card className="p-4">
      <p className="text-xs font-medium text-ink/60">{label}</p>
      <p className="mt-1 text-3xl font-semibold tabular-nums">{value}</p>
      {hint && <p className="text-xs text-slate-500">{hint}</p>}
    </Card>
  );
}

const sentence = (s: string) => s.charAt(0).toUpperCase() + s.slice(1);
