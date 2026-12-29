import { apiPost } from "./client";

// Shapes from backend/receivablesos/api/matching.py and api/schemas.py.

export interface MatchingRunResult {
  transactions_evaluated: number;
  suggestions_created: number;
}

// Uses the backend defaults (3-day window, no forced re-run).
export function runMatching(): Promise<MatchingRunResult> {
  return apiPost<MatchingRunResult>("/matching/run", {});
}
