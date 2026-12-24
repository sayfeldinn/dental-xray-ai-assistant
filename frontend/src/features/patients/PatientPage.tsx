import { useState, type FormEvent } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "../../lib/api";
import { ageFrom, dateTime } from "../../lib/format";
import type { Patient } from "../../lib/types";
import { Badge, Button, Card, Empty, ErrorNote, Pagination, Spinner } from "../../components/common/ui";
import { PatientForm } from "./PatientForm";

const SCAN_TONE = { uploaded: "slate", processing: "violet", analyzed: "sky", reviewed: "emerald", failed: "rose" } as const;
const SCAN_PAGE_SIZE = 20;

export function PatientPage() {
  const { patientId = "" } = useParams();
  const [scanPage, setScanPage] = useState(1);
  const patient = useQuery({ queryKey: ["patient", patientId], queryFn: () => api.getPatient(patientId) });
  const scans = useQuery({
    queryKey: ["scans", patientId, scanPage],
    queryFn: () => api.listScans(patientId, { page: scanPage, page_size: SCAN_PAGE_SIZE }),
  });

  if (patient.isLoading) return <Spinner />;
  if (patient.error) return <ErrorNote error={patient.error} />;
  const p = patient.data!;

  return (
    <div className="space-y-4">
      <Link to="/" className="text-sm text-brand-700 hover:underline">← Patients</Link>
      <ProfileCard p={p} />
      <PatientActions p={p} />
      <div className="grid gap-4 lg:grid-cols-3">
        <Card className="lg:col-span-2">
          <h2 className="border-b border-slate-200 px-4 py-2.5 font-semibold">Panoramic scans</h2>
          {scans.isLoading && <Spinner />}
          <div className="p-3"><ErrorNote error={scans.error} /></div>
          {scans.data?.scans.length === 0 && <Empty>No scans yet. Upload one to start the review.</Empty>}
          <ul className="divide-y divide-slate-100">
            {scans.data?.scans.map((s) => (
              <li key={s.id} className="flex items-center gap-3 px-4 py-2.5 text-sm">
                <Link to={`/scans/${s.id}`} className="font-medium text-brand-700 hover:underline">{dateTime(s.created_at)}</Link>
                <span className="text-slate-500">{s.scan_type}</span>
                <span className="ml-auto"><Badge tone={SCAN_TONE[s.status]}>{s.status}</Badge></span>
              </li>
            ))}
          </ul>
          {scans.data && (
            <Pagination page={scans.data.page} pageSize={scans.data.page_size} total={scans.data.total} onPage={setScanPage} label="scans" />
          )}
        </Card>
        <div className="space-y-4">
          <UploadCard patientId={p.id} />
          <CbctCard patientId={p.id} />
        </div>
      </div>
    </div>
  );
}

function ProfileCard({ p }: { p: Patient }) {
  const chips = (items: string[], tone: "rose" | "violet" | "amber", empty: string) =>
    items.length ? items.map((x) => <Badge key={x} tone={tone}>{x}</Badge>) : <span className="text-sm text-slate-400">{empty}</span>;
  return (
    <Card className="p-4">
      <div className="flex flex-wrap items-baseline gap-x-4 gap-y-1">
        <h1 className="display text-3xl">{p.first_name} {p.last_name}</h1>
        <span className="text-sm text-slate-600">{ageFrom(p.date_of_birth)} years · {p.gender} · {p.weight_kg ? `${p.weight_kg} kg` : "weight not recorded"}</span>
      </div>
      <p className="mt-1 text-xs text-slate-500">These fields drive the contraindication checks. Keep them current before generating a plan.</p>
      <dl className="mt-3 grid gap-3 sm:grid-cols-3">
        <div><dt className="mb-1 text-xs font-medium uppercase text-slate-500">Allergies</dt><dd className="flex flex-wrap gap-1">{chips(p.allergies, "rose", "None recorded")}</dd></div>
        <div><dt className="mb-1 text-xs font-medium uppercase text-slate-500">Medications</dt><dd className="flex flex-wrap gap-1">{chips(p.current_medications, "violet", "None recorded")}</dd></div>
        <div><dt className="mb-1 text-xs font-medium uppercase text-slate-500">Conditions</dt><dd className="flex flex-wrap gap-1">{chips(p.medical_conditions, "amber", "None recorded")}</dd></div>
      </dl>
      <p className="mt-3 text-xs text-slate-500">{p.training_consent ? "Consented to training use of de-identified radiographs." : "No training consent: this patient's radiographs are never exported for training."}</p>
    </Card>
  );
}

function PatientActions({ p }: { p: Patient }) {
  const qc = useQueryClient();
  const navigate = useNavigate();
  const [editing, setEditing] = useState(false);
  const update = useMutation({
    mutationFn: (data: Parameters<typeof api.updatePatient>[1]) => api.updatePatient(p.id, data),
    onSuccess: () => { setEditing(false); qc.invalidateQueries({ queryKey: ["patient", p.id] }); qc.invalidateQueries({ queryKey: ["patients"] }); },
  });
  const remove = useMutation({
    mutationFn: () => api.deletePatient(p.id),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ["patients"] }); navigate("/"); },
  });
  const confirmDelete = () => {
    if (window.confirm(`Delete ${p.first_name} ${p.last_name} and ALL their scans, findings, treatments and prescriptions? This cannot be undone.`)) remove.mutate();
  };

  if (editing) {
    return (
      <Card className="p-4">
        <h2 className="mb-3 font-semibold">Edit patient</h2>
        <PatientForm initial={p} submitLabel="Save changes" busy={update.isPending} error={update.error} onSubmit={(d) => update.mutate(d)} onCancel={() => setEditing(false)} />
      </Card>
    );
  }
  return (
    <div className="flex flex-wrap items-center gap-2">
      <Button variant="secondary" onClick={() => setEditing(true)}>Edit patient</Button>
      <Button variant="ghost" className="text-rose-700" disabled={remove.isPending} onClick={confirmDelete}>Delete patient</Button>
      <ErrorNote error={remove.error} />
    </div>
  );
}

function UploadCard({ patientId }: { patientId: string }) {
  const qc = useQueryClient();
  const [file, setFile] = useState<File | null>(null);
  const [analyze, setAnalyze] = useState(true);
  const [confidence, setConfidence] = useState(0.2);
  const upload = useMutation({
    mutationFn: () => api.uploadScan(patientId, file!, analyze, confidence),
    onSettled: () => qc.invalidateQueries({ queryKey: ["scans", patientId] }),
  });
  const submit = (e: FormEvent) => { e.preventDefault(); if (file) upload.mutate(); };

  return (
    <Card className="p-4">
      <h2 className="mb-3 font-semibold">Upload X-ray</h2>
      <form onSubmit={submit} className="space-y-3 text-sm">
        <input type="file" accept="image/png,image/jpeg,image/webp" aria-label="X-ray image" onChange={(e) => setFile(e.target.files?.[0] ?? null)} className="block w-full text-sm file:mr-3 file:rounded-md file:border-0 file:bg-brand-50 file:px-3 file:py-1.5 file:text-brand-700" />
        <label className="flex items-center gap-2"><input type="checkbox" checked={analyze} onChange={(e) => setAnalyze(e.target.checked)} /> Run AI analysis now</label>
        <label className="flex items-center gap-2">
          Detection confidence
          <select value={confidence} onChange={(e) => setConfidence(Number(e.target.value))} disabled={!analyze}
            className="rounded-md border border-slate-300 px-2 py-1">
            <option value={0.2}>0.20 (default)</option>
            <option value={0.3}>0.30</option>
            <option value={0.5}>0.50</option>
          </select>
        </label>
        <Button type="submit" disabled={!file || upload.isPending}>{upload.isPending ? "Uploading and analysing…" : "Upload"}</Button>
        {upload.data && (
          <p className="text-emerald-700">
            Uploaded. {upload.data.findings_count} finding(s) to review. <Link className="underline" to={`/scans/${upload.data.scan_id}`}>Open scan</Link>
          </p>
        )}
        <ErrorNote error={upload.error} />
      </form>
    </Card>
  );
}

/** CBCT concept preview: opens a public sample study; upload is not built yet. */
function CbctCard({ patientId }: { patientId: string }) {
  return (
    <Card className="p-4">
      <div className="flex items-center gap-2">
        <h2 className="font-semibold">CBCT studies</h2>
        <Badge tone="amber">Preview</Badge>
      </div>
      <p className="mt-1 text-sm text-slate-600">3D cone-beam CT with guided reading: linked views, nerve canal, findings explained in plain language.</p>
      <Link to={`/patients/${patientId}/cbct`} className="mt-3 inline-flex rounded-full bg-brand-600 px-4 py-1.5 text-sm font-semibold text-white hover:bg-brand-700">
        Open sample CBCT study
      </Link>
      <p className="mt-2 text-xs text-slate-500">Uses a public sample scan with simulated findings. Uploading your own CBCT (DICOM) is coming next.</p>
    </Card>
  );
}
