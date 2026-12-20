import { useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { api } from "../../lib/api";
import { pct, toothName } from "../../lib/format";
import { diseaseKind } from "../../lib/findingStyle";
import { DISEASES, effective, type Finding, type FindingListResponse } from "../../lib/types";
import { ReviewBadge } from "../../components/common/badges";
import { Button, ErrorNote, Input, Select, Textarea } from "../../components/common/ui";

const FDI = /^[1-4][1-8]$/;
const sameBox = (a: number[], b: number[]) => a.length === b.length && a.every((v, i) => Math.round(v) === Math.round(b[i]));

/** Refresh everything a review decision can change: the list, the ledger, the review state, the scan status. */
export function invalidateReview(qc: ReturnType<typeof useQueryClient>, scanId: string) {
  for (const key of ["findings", "feedback", "review", "scan"]) qc.invalidateQueries({ queryKey: [key, scanId] });
}

/**
 * Step 3: the dentist confirms, rejects or corrects one finding. A correction can change the disease,
 * the tooth number and the box at once; the AI's own output is kept beside it for retraining.
 * A finding the dentist drew can be edited or removed, but not "rejected".
 */
export function FindingCard({ finding: f, selected, onSelect, draftBox, onAdjustBox, onStopAdjusting }: {
  finding: Finding;
  selected: boolean;
  onSelect: () => void;
  /** The box being edited on the radiograph for this finding, or null when none is. */
  draftBox: number[] | null;
  onAdjustBox: (box: number[]) => void;
  onStopAdjusting: () => void;
}) {
  const qc = useQueryClient();
  const shown = effective(f);
  const mine = f.source === "dentist";
  const [editing, setEditing] = useState(f.review_status === "pending");
  const [disease, setDisease] = useState(shown.disease);
  const [tooth, setTooth] = useState(shown.tooth_fdi);
  const [notes, setNotes] = useState(f.dentist_notes ?? "");

  const box = draftBox ?? f.confirmed_box ?? null;
  const changes = {
    confirmed_disease: disease !== f.disease ? disease : undefined,
    confirmed_tooth_fdi: tooth !== f.tooth_fdi ? tooth : undefined,
    confirmed_box: box && !sameBox(box, f.box) ? box : undefined,
  };
  const corrected = Object.values(changes).some((v) => v !== undefined);
  const toothValid = FDI.test(tooth);

  const done = (updated?: Finding) => {
    setEditing(false);
    onStopAdjusting();
    // Show the saved review at once; the refetch below can lag behind the closed editor.
    if (updated) {
      qc.setQueryData<FindingListResponse>(["findings", f.scan_id], (old) =>
        old && { ...old, findings: old.findings.map((x) => (x.id === updated.id ? updated : x)) });
    }
    invalidateReview(qc, f.scan_id);
  };
  const review = useMutation({
    mutationFn: (status: "confirmed" | "rejected" | "modified") => api.reviewFinding({
      finding_id: f.id, review_status: status, dentist_notes: notes.trim() || undefined,
      ...(status === "modified" ? changes : {}),
    }),
    onSuccess: done,
  });
  const remove = useMutation({ mutationFn: () => api.removeFinding(f.id), onSuccess: () => done() });
  const busy = review.isPending || remove.isPending;
  const kind = diseaseKind(shown.disease);

  return (
    <div className={`rounded-lg p-3 ring-1 transition ${selected ? "bg-brand-50 ring-brand-600" : "bg-white ring-slate-200"}`} onClick={onSelect}>
      <div className="flex flex-wrap items-center gap-2">
        <span className="h-3 w-3 rounded-sm" style={{ background: kind.color }} aria-hidden />
        <span className="font-semibold">FDI {shown.tooth_fdi}</span>
        <span className="text-xs text-slate-500">{toothName(shown.tooth_fdi)}</span>
        <span className="ml-auto"><ReviewBadge status={f.review_status} /></span>
      </div>
      <p className="mt-1 text-sm">
        {mine
          ? <>Added by the dentist: <strong>{shown.disease}</strong> <span className="text-slate-500">(missed by the AI)</span></>
          : <>AI: <strong>{f.disease}</strong> on {f.tooth_fdi} <span className="text-slate-500">({f.disease_confidence != null ? pct(f.disease_confidence) : "?"} confidence)</span></>}
        {!mine && (f.confirmed_disease || f.confirmed_tooth_fdi) && <> → dentist: <strong>{shown.disease}</strong> on {shown.tooth_fdi}</>}
        {!mine && f.confirmed_box && <span className="text-slate-500"> · box corrected</span>}
      </p>
      {f.dentist_notes && !editing && <p className="mt-1 text-xs text-slate-600">Note: {f.dentist_notes}</p>}

      {editing ? (
        <div className="mt-2 space-y-2" onClick={(e) => e.stopPropagation()}>
          <div className="flex flex-wrap items-center gap-2 text-sm">
            <span className="text-slate-600">Diagnosis</span>
            <Select value={disease} onChange={(e) => setDisease(e.target.value)} aria-label={`Diagnosis for tooth ${shown.tooth_fdi}`} className="max-w-44">
              {DISEASES.map((d) => <option key={d}>{d}</option>)}
            </Select>
            <span className="text-slate-600">Tooth</span>
            <Input value={tooth} onChange={(e) => setTooth(e.target.value.trim())} aria-label="Tooth number (FDI)" className="w-16" maxLength={2} />
          </div>
          {!toothValid && <p className="text-xs text-rose-700">Tooth must be two digits: quadrant 1-4, then tooth 1-8.</p>}
          <div className="flex flex-wrap items-center gap-2 text-sm">
            {draftBox
              ? <>
                  <span className="text-slate-700">Adjust the box on the radiograph.</span>
                  <Button variant="ghost" onClick={onStopAdjusting}>Undo box change</Button>
                </>
              : <Button variant="secondary" onClick={() => onAdjustBox(shown.box)}>Adjust box</Button>}
          </div>
          <Textarea placeholder="Notes (optional)" value={notes} onChange={(e) => setNotes(e.target.value)} aria-label="Notes" />
          <div className="flex flex-wrap gap-2">
            {corrected
              ? <Button variant="primary" disabled={busy || !toothValid} onClick={() => review.mutate("modified")}>Save correction</Button>
              : <Button variant="success" disabled={busy} onClick={() => review.mutate("confirmed")}>Confirm</Button>}
            {mine
              ? <Button variant="secondary" disabled={busy} onClick={() => window.confirm("Remove the finding you drew?") && remove.mutate()}>Remove</Button>
              : <Button variant="secondary" disabled={busy} onClick={() => review.mutate("rejected")}>Reject (false positive)</Button>}
            {f.review_status !== "pending" && <Button variant="ghost" onClick={() => { setEditing(false); onStopAdjusting(); }}>Cancel</Button>}
          </div>
          <ErrorNote error={review.error ?? remove.error} />
        </div>
      ) : (
        <Button variant="ghost" className="mt-1 -ml-2" onClick={(e) => { e.stopPropagation(); setEditing(true); }}>Change review</Button>
      )}
    </div>
  );
}
