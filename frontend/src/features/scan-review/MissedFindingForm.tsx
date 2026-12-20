import { useState, type FormEvent } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { api } from "../../lib/api";
import { DISEASES } from "../../lib/types";
import { Button, ErrorNote, Field, Input, Select } from "../../components/common/ui";
import { invalidateReview } from "./FindingCard";

const MIN_SIDE = 4;

/**
 * Add a lesion the AI missed by drawing its box on the radiograph. It becomes a confirmed finding,
 * reaches the treatment plan, and is logged as a false negative, so the next model learns it.
 */
export function MissedFindingForm({ scanId, drawing, box, onStart, onFinish }: {
  scanId: string;
  drawing: boolean;
  box: number[] | null;
  onStart: () => void;
  onFinish: () => void;
}) {
  const qc = useQueryClient();
  const [fdi, setFdi] = useState("");
  const [disease, setDisease] = useState<string>(DISEASES[0]);
  const [notes, setNotes] = useState("");
  const add = useMutation({
    mutationFn: () => api.addFinding({ scan_id: scanId, tooth_fdi: fdi.trim(), disease, box: box!, dentist_notes: notes.trim() || undefined }),
    onSuccess: () => { setFdi(""); setNotes(""); onFinish(); invalidateReview(qc, scanId); },
  });
  const boxReady = !!box && box[2] - box[0] >= MIN_SIDE && box[3] - box[1] >= MIN_SIDE;
  const submit = (e: FormEvent) => { e.preventDefault(); if (boxReady) add.mutate(); };

  if (!drawing) {
    return (
      <div className="rounded-lg bg-slate-50 p-3 ring-1 ring-slate-200">
        <p className="text-sm font-medium">Missed by the AI?</p>
        <p className="mt-0.5 text-xs text-slate-600">Draw a box around it. It is added to the plan and teaches the next model.</p>
        <Button variant="secondary" className="mt-2" onClick={onStart}>Draw a missed finding</Button>
        {add.isSuccess && <span className="ml-2 text-xs text-emerald-700">Added.</span>}
      </div>
    );
  }
  return (
    <form onSubmit={submit} className="space-y-2 rounded-lg bg-brand-50 p-3 ring-1 ring-brand-600">
      <p className="text-sm font-medium">{boxReady ? "Box drawn. Now name the finding." : "Drag across the lesion on the radiograph."}</p>
      <div className="grid grid-cols-2 gap-2">
        <Field label="Tooth (FDI)"><Input required pattern="[1-4][1-8]" title="Two digits: quadrant 1-4, tooth 1-8" placeholder="e.g. 36" value={fdi} onChange={(e) => setFdi(e.target.value)} /></Field>
        <Field label="Finding"><Select value={disease} onChange={(e) => setDisease(e.target.value)}>{DISEASES.map((d) => <option key={d}>{d}</option>)}</Select></Field>
      </div>
      <Input placeholder="Notes (optional)" value={notes} onChange={(e) => setNotes(e.target.value)} aria-label="Missed finding notes" />
      <div className="flex items-center gap-2">
        <Button type="submit" disabled={!boxReady || add.isPending}>Add finding</Button>
        <Button variant="ghost" onClick={onFinish}>Cancel</Button>
      </div>
      <ErrorNote error={add.error} />
    </form>
  );
}
