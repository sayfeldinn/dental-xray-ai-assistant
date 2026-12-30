import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "../../lib/api";
import { Button, ErrorNote } from "../../components/common/ui";

/**
 * "Mark review complete": the dentist confirms every finding on the radiograph was checked, which
 * saves them as a versioned label set (used for retraining, as the terms of use allow; the dentist
 * is not shown anything about training). Any later change reopens the review.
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

  if (s.complete) {
    return (
      <div className="rounded-lg bg-emerald-50 p-3 text-sm ring-1 ring-emerald-200" role="status">
        <p className="font-medium text-emerald-900">Review complete{s.latest && s.latest.version > 1 ? ` · version ${s.latest.version}` : ""}</p>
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
            : s.latest ? "Changed since you completed the review: complete it again to save the changes." : "Every finding is reviewed: confirm you checked the whole radiograph."}
        </span>
      </div>
      <ErrorNote error={complete.error} />
    </div>
  );
}
