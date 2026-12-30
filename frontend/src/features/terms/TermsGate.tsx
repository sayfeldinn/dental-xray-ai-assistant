import { useState, type ReactNode } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "../../lib/api";
import { Button, Card, ErrorNote, Spinner } from "../../components/common/ui";
import { TERMS, TERMS_VERSION } from "./terms";

const termsKey = (userId: string) => ["terms", userId];

/**
 * Nothing in the app opens until the signed-in dentist has accepted the current terms of use.
 * The server records the acceptance; a scan is used for retraining only if its dentist accepted.
 */
export function TermsGate({ userId, onSignOut, children }: { userId: string; onSignOut: () => void; children: ReactNode }) {
  const status = useQuery({ queryKey: termsKey(userId), queryFn: api.terms });

  if (status.isLoading) return <Spinner label="Loading…" />;
  if (status.error) {
    return (
      <div className="mx-auto max-w-md space-y-3 p-8">
        <ErrorNote error={status.error} />
        <div className="flex gap-2">
          <Button onClick={() => void status.refetch()}>Try again</Button>
          <Button variant="ghost" onClick={onSignOut}>Sign out</Button>
        </div>
      </div>
    );
  }
  if (!status.data?.accepted) return <AcceptTerms userId={userId} onSignOut={onSignOut} />;
  return <>{children}</>;
}

function AcceptTerms({ userId, onSignOut }: { userId: string; onSignOut: () => void }) {
  const qc = useQueryClient();
  const [agreed, setAgreed] = useState(false);
  const accept = useMutation({
    mutationFn: () => api.acceptTerms(TERMS_VERSION),
    onSuccess: (data) => qc.setQueryData(termsKey(userId), data),
  });

  return (
    <div className="min-h-full bg-petal px-4 py-10">
      <Card className="mx-auto max-w-2xl p-6 sm:p-8">
        <h1 className="display text-3xl">Terms of use</h1>
        <p className="mt-1 text-sm text-ink/70">Please read and accept these terms before using DentalAI.</p>
        <div className="mt-5 max-h-[55vh] overflow-y-auto rounded-xl bg-white pr-2 ring-1 ring-brand-100" tabIndex={0} aria-label="Terms of use text">
          <div className="p-4"><TermsText /></div>
        </div>
        <label className="mt-5 flex items-start gap-2 text-sm">
          <input type="checkbox" className="mt-0.5" checked={agreed} onChange={(e) => setAgreed(e.target.checked)} />
          <span>I have read and accept the terms of use, including the use of de-identified X-rays and findings to improve the AI.</span>
        </label>
        <ErrorNote error={accept.error} />
        <div className="mt-4 flex flex-wrap items-center gap-3">
          <Button disabled={!agreed || accept.isPending} onClick={() => accept.mutate()}>{accept.isPending ? "Saving…" : "Accept and continue"}</Button>
          <Button variant="ghost" onClick={onSignOut}>Sign out</Button>
          <span className="ml-auto text-xs text-slate-500">Version {TERMS_VERSION}</span>
        </div>
      </Card>
    </div>
  );
}

/** The terms again, read-only, with the date the dentist accepted them. */
export function TermsPage({ userId }: { userId: string }) {
  const status = useQuery({ queryKey: termsKey(userId), queryFn: api.terms });
  const acceptedAt = status.data?.accepted_at;
  return (
    <Card className="mx-auto max-w-3xl p-6 sm:p-8">
      <h1 className="display text-3xl">Terms of use</h1>
      <p className="mt-1 text-sm text-slate-500">
        Version {TERMS_VERSION}{acceptedAt && ` · accepted on ${new Date(acceptedAt).toLocaleDateString()}`}
      </p>
      <div className="mt-5"><TermsText /></div>
    </Card>
  );
}

function TermsText() {
  return (
    <div className="space-y-4 text-sm leading-relaxed text-ink/85">
      {TERMS.map((s) => (
        <section key={s.heading}>
          <h2 className="font-semibold text-ink">{s.heading}</h2>
          {s.paragraphs?.map((p) => <p key={p} className="mt-1.5">{p}</p>)}
          {s.bullets && <ul className="mt-1.5 list-disc space-y-1 pl-5">{s.bullets.map((b) => <li key={b}>{b}</li>)}</ul>}
        </section>
      ))}
    </div>
  );
}
