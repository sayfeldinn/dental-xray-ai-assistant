import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "../../lib/api";
import { Button, ErrorNote } from "../../components/common/ui";

/**
 * "Mark review complete": the dentist confirms every finding on the radiograph was checked, which
 * freezes them as a versioned set of training labels. Any later change reopens the review.
 */
export function ReviewBar({ scanId, pending }: { scanId: string; pending: number }) {
  const qc = useQueryClient();
  const state = useQuery({ queryKey: ["review", scanId], queryFn: () => api.reviewState(scanId) });
  const complete = useMutation({
    mutationFn: () => api.completeReview(scanId),
    onSuccess: (data) => { qc.setQueryData(["review", scanId], data); qc.invalidateQueries({ queryKey: ["scan", scanId] }); },
  });
  const s = state.data;
  if (!s) return <ErrorNote error={state.error} />;
  const blockers = s.blockers.filter((b) => !b.startsWith("The review is not complete"));

  if (s.complete) {
    return (
      <div className="rounded-lg bg-emerald-50 p-3 text-sm ring-1 ring-emerald-200" role="status">
        <p className="font-medium text-emerald-900">Review complete · saved as training labels v{s.latest?.version}</p>
        {s.usable_for_training
          ? <p className="mt-0.5 text-xs text-emerald-800">Ready for the next training export.</p>
          : <p className="mt-0.5 text-xs text-amber-800">Not used for training yet: {blockers.join("; ")}.</p>}
      </div>
    );
  }
  return (
    <div className="rounded-lg bg-white p-3 text-sm ring-1 ring-slate-200">
      <div className="flex flex-wrap items-center gap-2">
        <Button variant="success" disabled={pending > 0 || complete.isPending} onClick={() => complete.mutate()}>Mark review complete</Button>
        <span className="text-xs text-slate-600">
          {pending > 0
            ? `${pending} finding${pending === 1 ? "" : "s"} still to review.`
            : s.latest ? `Changed since labels v${s.latest.version}: complete it again to save a new version.` : "Every finding is reviewed: confirm you checked the whole radiograph."}
        </span>
      </div>
      <ErrorNote error={complete.error} />
    </div>
  );
}
