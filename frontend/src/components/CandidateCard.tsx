import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import type { BankTransaction, Candidate } from "../api/investigation";
import {
  REJECTION_REASONS,
  addSuggestionNote,
  approveSuggestion,
  getSuggestionHistory,
  rejectSuggestion,
} from "../api/review";
import type { RejectionReason } from "../api/review";
import StatusBadge from "./StatusBadge";
import { formatAmount, formatDate } from "../lib/format";

// Friendly labels for evidence keys written by backend matching.py.
// Unknown keys are still shown, with their raw name.
const EVIDENCE_LABELS: Record<string, string> = {
  amount_match: "Amount matches",
  amount: "Amount",
  bank_date: "Bank date",
  receipt_date: "Receipt date",
  date_difference_days: "Date difference (days)",
  date_window_days: "Date window (days)",
  bank_reference: "Bank reference",
  instrument_number: "Cheque / instrument no.",
  reference_match: "Reference matches",
  rule_version: "Rule version",
};

function showValue(value: unknown): string {
  if (value === true) return "Yes";
  if (value === false) return "No";
  if (value === null || value === undefined) return "Not available";
  return String(value);
}

const BAND_TONE = { strong: "ok", medium: "warning", low: "error" } as const;

interface Props {
  transaction: BankTransaction;
  candidate: Candidate;
  creditApproved: boolean; // backend says this credit already has an approved match
}

// One candidate Tally receipt for a bank credit: evidence, decision
// buttons and review history. The backend enforces every rule; this
// component only sends the action and shows the backend's answer.
export default function CandidateCard({ transaction, candidate, creditApproved }: Props) {
  const { suggestion, receipt, customer, latest_decision: decision } = candidate;
  const queryClient = useQueryClient();
  const [mode, setMode] = useState<"idle" | "confirm-approve" | "reject" | "note">("idle");
  const [reason, setReason] = useState<RejectionReason | "">("");
  const [note, setNote] = useState("");

  const history = useQuery({
    queryKey: ["history", suggestion.id],
    queryFn: () => getSuggestionHistory(suggestion.id),
  });

  // After any confirmed action: reload queue + history from the backend.
  function refresh() {
    void queryClient.invalidateQueries({ queryKey: ["investigation"] });
    void queryClient.invalidateQueries({ queryKey: ["history", suggestion.id] });
    void queryClient.invalidateQueries({ queryKey: ["review-events"] });
    setMode("idle");
    setReason("");
    setNote("");
  }

  const approve = useMutation({ mutationFn: () => approveSuggestion(suggestion.id), onSuccess: refresh });
  const reject = useMutation({
    mutationFn: () => rejectSuggestion(suggestion.id, reason as RejectionReason, note.trim() || null),
    onSuccess: refresh,
  });
  const addNote = useMutation({ mutationFn: () => addSuggestionNote(suggestion.id, note.trim()), onSuccess: refresh });

  const busy = approve.isPending || reject.isPending || addNote.isPending;
  const error = approve.error ?? reject.error ?? addNote.error;
  const decided = decision !== null;
  const noteMissing = reason === "other" && note.trim() === "";

  return (
    <div className="rounded-lg border border-slate-200 bg-white p-5 space-y-4">
      <div className="flex items-start justify-between gap-4">
        <div>
          <p className="text-sm font-semibold">{customer.ledger_name}</p>
          <p className="text-xs text-slate-500">
            {receipt.voucher_type} {receipt.voucher_no} · FY {receipt.fy} · {formatDate(receipt.voucher_date)} · {receipt.counter_ledger_name}
          </p>
        </div>
        <div className="flex gap-2">
          <StatusBadge tone={BAND_TONE[suggestion.band] ?? "pending"}>Band: {suggestion.band}</StatusBadge>
          {decision?.event_type === "approved" && <StatusBadge tone="ok">Approved</StatusBadge>}
        </div>
      </div>

      <div className="grid grid-cols-2 gap-4 text-sm">
        <div className="rounded-md bg-slate-50 p-3">
          <p className="text-xs text-slate-500 mb-1">Bank credit</p>
          <p className="tabular-nums font-medium">{formatAmount(transaction.amount)}</p>
          <p className="text-xs">{formatDate(transaction.txn_date)} · Ref {transaction.bank_ref ?? "none"}</p>
        </div>
        <div className="rounded-md bg-slate-50 p-3">
          <p className="text-xs text-slate-500 mb-1">Tally receipt</p>
          <p className="tabular-nums font-medium">{formatAmount(receipt.amount)}</p>
          <p className="text-xs">{formatDate(receipt.voucher_date)} · Cheque {receipt.instrument_number ?? "none"}</p>
        </div>
      </div>

      <div>
        <p className="text-xs font-semibold text-slate-500 mb-1">Evidence (from the backend)</p>
        <dl className="grid grid-cols-2 gap-x-4 gap-y-1 text-sm">
          {Object.entries(suggestion.evidence).map(([key, value]) => (
            <div key={key} className="contents">
              <dt className="text-slate-500">{EVIDENCE_LABELS[key] ?? key}</dt>
              <dd className="font-mono text-xs">{showValue(value)}</dd>
            </div>
          ))}
        </dl>
      </div>

      {!decided && mode === "idle" && (
        <div className="flex gap-2">
          <button type="button" disabled={busy || creditApproved} onClick={() => setMode("confirm-approve")}
            className="rounded-md bg-emerald-700 px-3 py-1.5 text-sm text-white hover:bg-emerald-800 disabled:opacity-40">
            Approve
          </button>
          <button type="button" disabled={busy} onClick={() => setMode("reject")}
            className="rounded-md border border-red-300 px-3 py-1.5 text-sm text-red-700 hover:bg-red-50 disabled:opacity-40">
            Reject
          </button>
          <button type="button" disabled={busy} onClick={() => setMode("note")}
            className="rounded-md border border-slate-300 px-3 py-1.5 text-sm hover:bg-slate-50 disabled:opacity-40">
            Add note
          </button>
        </div>
      )}
      {!decided && creditApproved && (
        <p className="text-xs text-slate-500">This bank credit already has an approved match.</p>
      )}

      {mode === "confirm-approve" && (
        <div className="rounded-md border border-emerald-200 bg-emerald-50 p-3 text-sm space-y-2">
          <p>
            Approve: bank credit {formatAmount(transaction.amount)} on {formatDate(transaction.txn_date)} is
            {" "}{receipt.voucher_type} {receipt.voucher_no} from {customer.ledger_name}?
          </p>
          <div className="flex gap-2">
            <button type="button" disabled={busy} onClick={() => approve.mutate()}
              className="rounded-md bg-emerald-700 px-3 py-1.5 text-white disabled:opacity-40">
              {approve.isPending ? "Approving…" : "Yes, approve"}
            </button>
            <button type="button" disabled={busy} onClick={() => setMode("idle")} className="rounded-md border px-3 py-1.5">
              Cancel
            </button>
          </div>
        </div>
      )}

      {(mode === "reject" || mode === "note") && (
        <form
          className="space-y-2 text-sm"
          onSubmit={(e) => {
            e.preventDefault();
            if (busy) return;
            if (mode === "reject") reject.mutate();
            else addNote.mutate();
          }}
        >
          {mode === "reject" && (
            <select value={reason} onChange={(e) => setReason(e.target.value as RejectionReason)}
              className="w-full rounded-md border border-slate-300 px-2 py-1.5" aria-label="Rejection reason">
              <option value="">Choose a reason…</option>
              {REJECTION_REASONS.map((r) => (
                <option key={r.value} value={r.value}>{r.label}</option>
              ))}
            </select>
          )}
          <textarea value={note} onChange={(e) => setNote(e.target.value)} rows={2}
            placeholder={mode === "note" ? "Note (required)" : reason === "other" ? "Note (required for Other)" : "Note (optional)"}
            className="w-full rounded-md border border-slate-300 px-2 py-1.5" />
          <div className="flex gap-2">
            <button type="submit"
              disabled={busy || (mode === "reject" && (!reason || noteMissing)) || (mode === "note" && !note.trim())}
              className="rounded-md bg-slate-900 px-3 py-1.5 text-white disabled:opacity-40">
              {busy ? "Saving…" : mode === "reject" ? "Reject match" : "Save note"}
            </button>
            <button type="button" disabled={busy} onClick={() => setMode("idle")} className="rounded-md border px-3 py-1.5">
              Cancel
            </button>
          </div>
        </form>
      )}

      {error && <p className="rounded-md bg-red-50 p-2 text-sm text-red-800">Not saved: {error.message}</p>}

      <div>
        <p className="text-xs font-semibold text-slate-500 mb-1">Review history</p>
        {history.isPending && <p className="text-xs text-slate-500">Loading…</p>}
        {history.isError && <p className="text-xs text-red-700">{history.error.message}</p>}
        {history.isSuccess && history.data.length === 0 && <p className="text-xs text-slate-500">No review actions yet.</p>}
        {history.isSuccess && history.data.length > 0 && (
          <ul className="space-y-1 text-xs">
            {history.data.map((event) => (
              <li key={event.id}>
                <span className="font-medium">{event.event_type}</span> by {event.actor} ·{" "}
                {new Date(event.created_at).toLocaleString("en-IN")}
                {event.reason && <> · reason: {event.reason}</>}
                {event.note && <> · “{event.note}”</>}
              </li>
            ))}
          </ul>
        )}
      </div>
    </div>
  );
}
