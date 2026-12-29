import { apiGet } from "./client";

// Shapes returned by backend/receivablesos/api/investigation.py.
// Amounts are strings (e.g. "300.00") so no precision is lost; never do
// arithmetic on them in the browser.

export type InvestigationStatus =
  | "not_evaluated"
  | "unmatched"
  | "suggested"
  | "needs_review"
  | "approved"
  | "unparsed";

export interface BankTransaction {
  id: number;
  txn_date: string; // YYYY-MM-DD
  amount: string;
  direction: "credit" | "debit";
  narration: string;
  bank_ref: string | null;
  balance: string | null;
  parse_status: string;
  last_matched_at: string | null;
}

export interface Candidate {
  suggestion: {
    id: number;
    status: string;
    band: "strong" | "medium" | "low";
    evidence: Record<string, unknown>;
    created_at: string;
  };
  receipt: {
    id: number;
    fy: number;
    voucher_type: string;
    voucher_no: string;
    voucher_date: string;
    amount: string;
    instrument_number: string | null;
    counter_ledger_name: string;
  };
  customer: { id: number; ledger_name: string };
  latest_decision: {
    event_type: string;
    actor: string;
    reason: string | null;
    note: string | null;
    created_at: string;
  } | null;
}

export interface InvestigationItem {
  transaction: BankTransaction;
  status: InvestigationStatus;
  candidates: Candidate[];
}

export function getInvestigationQueue(
  includeResolved: boolean,
): Promise<InvestigationItem[]> {
  return apiGet<InvestigationItem[]>(
    `/investigation?include_resolved=${includeResolved}`,
  );
}
