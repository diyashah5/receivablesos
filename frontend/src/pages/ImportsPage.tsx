import { useRef, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Upload } from "lucide-react";
import {
  listImports,
  uploadBankCsv,
  uploadTallyDaybook,
} from "../api/imports";
import type { ImportRecord } from "../api/imports";
import StatusBadge from "../components/StatusBadge";

// Upload Tally Day Book XML and bank CSV files, show what the backend
// reported, and list previous imports. All parsing and validation happens
// in the backend; this page only sends the file and shows the answer.
export default function ImportsPage() {
  return (
    <div className="max-w-4xl space-y-8">
      <h1 className="text-xl font-semibold">Imports</h1>

      <div className="grid gap-6 md:grid-cols-2">
        <UploadCard
          title="Tally Day Book"
          description="Day Book exported from TallyPrime as XML."
          accept=".xml"
          extension=".xml"
          upload={uploadTallyDaybook}
          describeResult={(r) => [
            ["Receipts imported", r.receipts_imported],
            ["Receipts updated", r.receipts_updated],
            ["Receipts unchanged", r.receipts_unchanged],
            ["Customers created", r.customers_created],
          ]}
        />
        <UploadCard
          title="Bank statement"
          description="CSV with columns Date (DD-MM-YYYY), Amount, Narration, Reference, Balance."
          accept=".csv"
          extension=".csv"
          upload={uploadBankCsv}
          describeResult={(r) => [
            ["Transactions imported", r.transactions_imported],
            ["Transactions skipped", r.transactions_skipped],
          ]}
        />
      </div>

      <ImportHistory />
    </div>
  );
}

interface UploadCardProps<T extends { import_file_id: number }> {
  title: string;
  description: string;
  accept: string;
  extension: string;
  upload: (file: File) => Promise<T>;
  describeResult: (result: T) => [string, number][];
}

function UploadCard<T extends { import_file_id: number }>({
  title,
  description,
  accept,
  extension,
  upload,
  describeResult,
}: UploadCardProps<T>) {
  const queryClient = useQueryClient();
  const inputRef = useRef<HTMLInputElement>(null);
  const [file, setFile] = useState<File | null>(null);
  const [localError, setLocalError] = useState<string | null>(null);

  const mutation = useMutation({
    mutationFn: upload,
    onSuccess: () => {
      // Only after the backend confirms: refresh the history, clear the picker.
      void queryClient.invalidateQueries({ queryKey: ["imports"] });
      setFile(null);
      if (inputRef.current) inputRef.current.value = "";
    },
  });

  function handleSubmit(event: React.FormEvent) {
    event.preventDefault();
    if (!file || mutation.isPending) return; // no double submit
    // Convenience check only; the backend validates the file properly.
    if (!file.name.toLowerCase().endsWith(extension)) {
      setLocalError(`Please choose a ${extension} file.`);
      return;
    }
    setLocalError(null);
    mutation.mutate(file);
  }

  return (
    <form
      onSubmit={handleSubmit}
      className="rounded-lg border border-slate-200 bg-white p-5 space-y-4"
    >
      <div>
        <h2 className="text-sm font-semibold">{title}</h2>
        <p className="text-xs text-slate-500">{description}</p>
      </div>

      <input
        ref={inputRef}
        type="file"
        accept={accept}
        disabled={mutation.isPending}
        onChange={(e) => {
          setFile(e.target.files?.[0] ?? null);
          setLocalError(null);
          mutation.reset();
        }}
        className="block w-full text-sm file:mr-3 file:rounded-md file:border-0 file:bg-slate-100 file:px-3 file:py-1.5 file:text-sm"
      />

      <button
        type="submit"
        disabled={!file || mutation.isPending}
        className="inline-flex items-center gap-2 rounded-md bg-slate-900 px-3 py-1.5 text-sm text-white hover:bg-slate-700 disabled:opacity-40"
      >
        <Upload size={14} aria-hidden="true" />
        {mutation.isPending ? "Importing…" : "Import"}
      </button>

      {localError && <p className="text-sm text-red-700">{localError}</p>}

      {mutation.isError && (
        <div className="rounded-md bg-red-50 p-3 text-sm text-red-800">
          <p className="font-medium">Import failed. Nothing was saved.</p>
          <p>{mutation.error.message}</p>
        </div>
      )}

      {mutation.isSuccess && (
        <div className="rounded-md bg-emerald-50 p-3 text-sm text-emerald-900">
          <p className="font-medium">
            Import complete (import #{mutation.data.import_file_id})
          </p>
          <dl className="mt-2 grid grid-cols-2 gap-x-4 gap-y-1">
            {describeResult(mutation.data).map(([label, value]) => (
              <div key={label} className="contents">
                <dt className="text-emerald-800">{label}</dt>
                <dd className="text-right tabular-nums">{value}</dd>
              </div>
            ))}
          </dl>
        </div>
      )}
    </form>
  );
}

const KIND_LABELS: Record<ImportRecord["file_kind"], string> = {
  tally_daybook: "Tally Day Book",
  bank_csv: "Bank CSV",
};

function ImportHistory() {
  const imports = useQuery({ queryKey: ["imports"], queryFn: listImports });

  return (
    <section>
      <h2 className="text-sm font-semibold mb-3">Import history</h2>
      <div className="rounded-lg border border-slate-200 bg-white overflow-hidden">
        {imports.isPending && (
          <p className="p-5 text-sm text-slate-500">Loading…</p>
        )}
        {imports.isError && (
          <p className="p-5 text-sm text-red-700">{imports.error.message}</p>
        )}
        {imports.isSuccess && imports.data.length === 0 && (
          <p className="p-5 text-sm text-slate-500">No files imported yet.</p>
        )}
        {imports.isSuccess && imports.data.length > 0 && (
          <table className="w-full text-sm">
            <thead className="bg-slate-50 text-left text-xs text-slate-500">
              <tr>
                <th className="px-4 py-2 font-medium">#</th>
                <th className="px-4 py-2 font-medium">File</th>
                <th className="px-4 py-2 font-medium">Type</th>
                <th className="px-4 py-2 font-medium">Imported at</th>
                <th className="px-4 py-2 font-medium text-right">Rows</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {imports.data.map((item) => (
                <tr key={item.id}>
                  <td className="px-4 py-2 tabular-nums">{item.id}</td>
                  <td className="px-4 py-2 font-mono text-xs">
                    {item.original_name}
                  </td>
                  <td className="px-4 py-2">
                    <StatusBadge tone="pending">
                      {KIND_LABELS[item.file_kind] ?? item.file_kind}
                    </StatusBadge>
                  </td>
                  <td className="px-4 py-2">
                    {new Date(item.imported_at).toLocaleString("en-IN")}
                  </td>
                  <td className="px-4 py-2 text-right tabular-nums">
                    {item.row_count}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
      <p className="mt-2 text-xs text-slate-500">
        A file that was already imported is refused, so the same data is never
        counted twice.
      </p>
    </section>
  );
}
