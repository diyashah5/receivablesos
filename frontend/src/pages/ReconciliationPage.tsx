import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Play } from "lucide-react";
import { getInvestigationQueue } from "../api/investigation";
import type { InvestigationItem, InvestigationStatus } from "../api/investigation";
import { runMatching } from "../api/matching";
import StatusBadge from "../components/StatusBadge";
import CandidateCard from "../components/CandidateCard";
import { formatAmount, formatDate } from "../lib/format";

// Labels and colours for the statuses the backend returns. The status
// itself is always decided by the backend, never here.
const STATUS_INFO: Record<
  InvestigationStatus,
  { label: string; tone: "ok" | "error" | "pending" | "warning" | "info" }
> = {
  not_evaluated: { label: "Not evaluated", tone: "pending" },
  unmatched: { label: "Unmatched", tone: "error" },
  suggested: { label: "Suggested (not approved)", tone: "info" },
  needs_review: { label: "Needs review", tone: "warning" },
  approved: { label: "Approved", tone: "ok" },
  unparsed: { label: "Unparsed", tone: "error" },
};

type StatusFilter = InvestigationStatus | "all";

// The investigation queue: bank credits with their backend status.
// Matching is triggered here, but run entirely by the backend.
export default function ReconciliationPage() {
  const queryClient = useQueryClient();
  const [includeResolved, setIncludeResolved] = useState(false);
  const [statusFilter, setStatusFilter] = useState<StatusFilter>("all");
  const [search, setSearch] = useState("");
  const [selectedId, setSelectedId] = useState<number | null>(null);

  const queue = useQuery({
    queryKey: ["investigation", includeResolved],
    queryFn: () => getInvestigationQueue(includeResolved),
  });

  const matching = useMutation({
    mutationFn: runMatching,
    onSuccess: () => {
      // Statuses change after matching: reload the queue from the backend.
      void queryClient.invalidateQueries({ queryKey: ["investigation"] });
    },
  });

  // Filtering only hides rows; it never changes or recalculates them.
  const term = search.trim().toLowerCase();
  const rows = (queue.data ?? []).filter((item) => {
    if (statusFilter !== "all" && item.status !== statusFilter) return false;
    if (!term) return true;
    const t = item.transaction;
    return (
      t.narration.toLowerCase().includes(term) ||
      (t.bank_ref ?? "").toLowerCase().includes(term)
    );
  });

  return (
    <div className="max-w-6xl space-y-6">
      <div className="flex items-center justify-between">
        <h1 className="text-xl font-semibold">Reconciliation</h1>
        <button
          type="button"
          onClick={() => matching.mutate()}
          disabled={matching.isPending}
          className="inline-flex items-center gap-2 rounded-md bg-slate-900 px-3 py-1.5 text-sm text-white hover:bg-slate-700 disabled:opacity-40"
        >
          <Play size={14} aria-hidden="true" />
          {matching.isPending ? "Matching…" : "Run matching"}
        </button>
      </div>

      {matching.isSuccess && (
        <p className="rounded-md bg-emerald-50 p-3 text-sm text-emerald-900">
          Matching finished: {matching.data.transactions_evaluated} credit(s)
          evaluated, {matching.data.suggestions_created} new suggestion(s).
          Suggestions still need a person to approve them.
        </p>
      )}
      {matching.isError && (
        <p className="rounded-md bg-red-50 p-3 text-sm text-red-800">
          Matching failed: {matching.error.message}
        </p>
      )}

      <div className="flex flex-wrap items-center gap-3 text-sm">
        <select
          value={statusFilter}
          onChange={(e) => setStatusFilter(e.target.value as StatusFilter)}
          className="rounded-md border border-slate-300 bg-white px-2 py-1.5"
          aria-label="Filter by status"
        >
          <option value="all">All statuses</option>
          {Object.entries(STATUS_INFO).map(([value, info]) => (
            <option key={value} value={value}>
              {info.label}
            </option>
          ))}
        </select>
        <input
          type="search"
          value={search}
          onChange={(e) => setSearch(e.target.value)}
          placeholder="Search narration or reference"
          className="w-64 rounded-md border border-slate-300 bg-white px-2 py-1.5"
        />
        <label className="inline-flex items-center gap-2">
          <input
            type="checkbox"
            checked={includeResolved}
            onChange={(e) => setIncludeResolved(e.target.checked)}
          />
          Show approved
        </label>
      </div>

      <div className="rounded-lg border border-slate-200 bg-white overflow-hidden">
        {queue.isPending && <p className="p-5 text-sm text-slate-500">Loading…</p>}
        {queue.isError && (
          <p className="p-5 text-sm text-red-700">{queue.error.message}</p>
        )}
        {queue.isSuccess && rows.length === 0 && (
          <p className="p-5 text-sm text-slate-500">
            {queue.data.length === 0
              ? "No bank credits to investigate. Import a bank statement first."
              : "No credits match these filters."}
          </p>
        )}
        {queue.isSuccess && rows.length > 0 && (
          <table className="w-full text-sm">
            <thead className="bg-slate-50 text-left text-xs text-slate-500">
              <tr>
                <th className="px-4 py-2 font-medium">Date</th>
                <th className="px-4 py-2 font-medium text-right">Amount</th>
                <th className="px-4 py-2 font-medium">Narration</th>
                <th className="px-4 py-2 font-medium">Reference</th>
                <th className="px-4 py-2 font-medium">Status</th>
                <th className="px-4 py-2 font-medium text-right">Candidates</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {rows.map(({ transaction: t, status, candidates }) => {
                const info = STATUS_INFO[status] ?? {
                  label: status,
                  tone: "pending" as const,
                };
                return (
                  <tr
                    key={t.id}
                    onClick={() => setSelectedId(t.id)}
                    className={`cursor-pointer hover:bg-slate-50 ${selectedId === t.id ? "bg-blue-50" : ""}`}
                  >
                    <td className="px-4 py-2 whitespace-nowrap">
                      {formatDate(t.txn_date)}
                    </td>
                    <td className="px-4 py-2 text-right tabular-nums">
                      {formatAmount(t.amount)}
                    </td>
                    <td className="px-4 py-2">{t.narration}</td>
                    <td className="px-4 py-2 font-mono text-xs">
                      {t.bank_ref ?? "—"}
                    </td>
                    <td className="px-4 py-2">
                      <StatusBadge tone={info.tone}>{info.label}</StatusBadge>
                    </td>
                    <td className="px-4 py-2 text-right tabular-nums">
                      {candidates.length}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        )}
      </div>
      {selectedId !== null && (
        <Detail
          item={queue.data?.find((i) => i.transaction.id === selectedId)}
          onClose={() => setSelectedId(null)}
        />
      )}

      <p className="text-xs text-slate-500">
        Click a row to see its candidates and evidence. Only bank credits are listed. "Suggested" means the system found a
        possible match; nothing is approved until a person approves it.
      </p>
    </div>
  );
}

// Detail of one bank credit: its candidate receipts, from the same backend
// response as the table (no extra calculation).
function Detail({
  item,
  onClose,
}: {
  item: InvestigationItem | undefined;
  onClose: () => void;
}) {
  if (!item) {
    return (
      <p className="rounded-md bg-slate-100 p-3 text-sm">
        This credit is no longer in the list (it may now be approved: tick
        "Show approved").{" "}
        <button type="button" onClick={onClose} className="underline">Close</button>
      </p>
    );
  }
  const { transaction, status, candidates } = item;
  return (
    <section className="space-y-3">
      <div className="flex items-center justify-between">
        <h2 className="text-sm font-semibold">
          Bank credit {formatAmount(transaction.amount)} · {formatDate(transaction.txn_date)} · {transaction.narration}
        </h2>
        <button type="button" onClick={onClose} className="text-sm underline">Close</button>
      </div>
      {candidates.length === 0 && (
        <p className="rounded-md bg-slate-100 p-3 text-sm">
          {status === "not_evaluated"
            ? "Matching has not run for this credit yet."
            : "No candidate Tally receipt. This payment may be missing in Tally and needs investigation."}
        </p>
      )}
      {candidates.map((candidate) => (
        <CandidateCard
          key={candidate.suggestion.id}
          transaction={transaction}
          candidate={candidate}
          creditApproved={status === "approved"}
        />
      ))}
    </section>
  );
}
