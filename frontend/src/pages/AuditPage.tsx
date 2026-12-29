import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { listReviewEvents } from "../api/audit";
import type { AuditEventType } from "../api/audit";
import StatusBadge from "../components/StatusBadge";
import { formatAmount, formatDate } from "../lib/format";

const EVENT_TONE = {
  approved: "ok",
  rejected: "error",
  note: "pending",
} as const;

// Read-only list of every review action, newest first, straight from
// GET /review-events. Nothing on this page can change an event.
export default function AuditPage() {
  const [eventType, setEventType] = useState<AuditEventType | null>(null);

  const events = useQuery({
    queryKey: ["review-events", eventType],
    queryFn: () => listReviewEvents(eventType),
  });

  return (
    <div className="max-w-6xl space-y-6">
      <h1 className="text-xl font-semibold">Audit history</h1>

      <select
        value={eventType ?? ""}
        onChange={(e) =>
          setEventType((e.target.value || null) as AuditEventType | null)
        }
        className="rounded-md border border-slate-300 bg-white px-2 py-1.5 text-sm"
        aria-label="Filter by event type"
      >
        <option value="">All events</option>
        <option value="approved">Approved</option>
        <option value="rejected">Rejected</option>
        <option value="note">Notes</option>
      </select>

      <div className="rounded-lg border border-slate-200 bg-white overflow-hidden">
        {events.isPending && <p className="p-5 text-sm text-slate-500">Loading…</p>}
        {events.isError && (
          <p className="p-5 text-sm text-red-700">{events.error.message}</p>
        )}
        {events.isSuccess && events.data.length === 0 && (
          <p className="p-5 text-sm text-slate-500">No review events yet.</p>
        )}
        {events.isSuccess && events.data.length > 0 && (
          <table className="w-full text-sm">
            <thead className="bg-slate-50 text-left text-xs text-slate-500">
              <tr>
                <th className="px-4 py-2 font-medium">When</th>
                <th className="px-4 py-2 font-medium">Event</th>
                <th className="px-4 py-2 font-medium">By</th>
                <th className="px-4 py-2 font-medium">Bank credit</th>
                <th className="px-4 py-2 font-medium">Tally receipt</th>
                <th className="px-4 py-2 font-medium">Reason / note</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {events.data.map((event) => (
                <tr key={event.id} className="align-top">
                  <td className="px-4 py-2 whitespace-nowrap">
                    {new Date(event.created_at).toLocaleString("en-IN")}
                  </td>
                  <td className="px-4 py-2">
                    <StatusBadge tone={EVENT_TONE[event.event_type] ?? "pending"}>
                      {event.event_type}
                    </StatusBadge>
                  </td>
                  <td className="px-4 py-2">{event.actor}</td>
                  <td className="px-4 py-2">
                    <span className="tabular-nums">
                      {formatAmount(event.bank_transaction.amount)}
                    </span>{" "}
                    · {formatDate(event.bank_transaction.txn_date)}
                    <div className="text-xs text-slate-500">
                      {event.bank_transaction.narration}
                    </div>
                  </td>
                  <td className="px-4 py-2">
                    {event.receipt.voucher_type} {event.receipt.voucher_no}
                    <div className="text-xs text-slate-500">
                      {event.receipt.customer}
                    </div>
                  </td>
                  <td className="px-4 py-2">
                    {event.reason && <div>Reason: {event.reason}</div>}
                    {event.note && <div className="text-slate-600">“{event.note}”</div>}
                    {!event.reason && !event.note && "—"}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
      <p className="text-xs text-slate-500">
        Read-only. Shows the newest 200 events, including ones on suggestions
        that were later superseded.
      </p>
    </div>
  );
}
