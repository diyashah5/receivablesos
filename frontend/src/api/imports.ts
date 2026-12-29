import { apiGet, apiUpload } from "./client";

// Shapes returned by backend/receivablesos/api/imports.py.

export interface TallyImportResult {
  import_file_id: number;
  receipts_imported: number;
  receipts_updated: number;
  receipts_unchanged: number;
  customers_created: number;
}

export interface BankImportResult {
  import_file_id: number;
  transactions_imported: number;
  transactions_skipped: number;
}

export interface ImportRecord {
  id: number;
  file_kind: "tally_daybook" | "bank_csv";
  original_name: string;
  imported_at: string; // ISO timestamp from the backend
  row_count: number;
}

export function uploadTallyDaybook(file: File): Promise<TallyImportResult> {
  return apiUpload<TallyImportResult>("/imports/tally", file);
}

export function uploadBankCsv(file: File): Promise<BankImportResult> {
  return apiUpload<BankImportResult>("/imports/bank", file);
}

export function listImports(): Promise<ImportRecord[]> {
  return apiGet<ImportRecord[]>("/imports");
}
