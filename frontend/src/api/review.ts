import { apiGet, apiPost } from "./client";

// Shapes from backend/receivablesos/api/review.py and api/schemas.py.
// The backend records every action as the fixed actor "local_reviewer".

export type RejectionReason =
  | "wrong_amount"
  | "wrong_customer"
  | "wrong_receipt"
  | "duplicate"
  | "other";

export const REJECTION_REASONS: { value: RejectionReason; label: string }[] = [
  { value: "wrong_amount", label: "Wrong amount" },
  { value: "wrong_customer", label: "Wrong customer" },
  { value: "wrong_receipt", label: "Wrong receipt" },
  { value: "duplicate", label: "Duplicate" },
  { value: "other", label: "Other (note required)" },
];

export interface ReviewEvent {
  id: number;
  event_type: "note" | "approved" | "rejected";
  actor: string;
  reason: RejectionReason | null;
  note: string | null;
  created_at: string;
}

export function approveSuggestion(id: number) {
  return apiPost<{ event_id: number; status: "approved" }>(
    `/suggestions/${id}/approve`,
    {},
  );
}

export function rejectSuggestion(
  id: number,
  reason: RejectionReason,
  note: string | null,
) {
  return apiPost<{ event_id: number; status: "rejected"; reason: string }>(
    `/suggestions/${id}/reject`,
    { reason, note },
  );
}

export function addSuggestionNote(id: number, note: string) {
  return apiPost<{ event_id: number; status: "note_added" }>(
    `/suggestions/${id}/notes`,
    { note },
  );
}

export function getSuggestionHistory(id: number) {
  return apiGet<ReviewEvent[]>(`/suggestions/${id}/history`);
}
