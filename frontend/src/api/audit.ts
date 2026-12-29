import { apiGet } from "./client";

// Shape returned by backend/receivablesos/api/audit.py (GET /review-events).
// Read-only: there is no way to edit or delete an audit event.

export type AuditEventType = "note" | "approved" | "rejected";

export interface AuditEvent {
  id: number;
  event_type: AuditEventType;
  actor: string;
  reason: string | null;
  note: string | null;
  created_at: string; // ISO timestamp
  suggestion_id: number;
  bank_transaction: {
    id: number;
    txn_date: string; // YYYY-MM-DD
    amount: string;
    narration: string;
  };
  receipt: {
    voucher_type: string;
    voucher_no: string;
    customer: string;
  };
}

export function listReviewEvents(
  eventType: AuditEventType | null,
): Promise<AuditEvent[]> {
  const query = eventType ? `?event_type=${eventType}` : "";
  return apiGet<AuditEvent[]>(`/review-events${query}`);
}
