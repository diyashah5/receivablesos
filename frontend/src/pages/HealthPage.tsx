import { useQuery } from "@tanstack/react-query";
import { RefreshCw } from "lucide-react";
import { getDatabaseHealth, getHealth } from "../api/health";
import StatusBadge from "../components/StatusBadge";

// Shows whether the FastAPI backend and its database respond.
// The UI only reports what the backend returned; it never assumes success.
export default function HealthPage() {
  const api = useQuery({ queryKey: ["health"], queryFn: getHealth });
  const db = useQuery({ queryKey: ["health", "db"], queryFn: getDatabaseHealth });

  return (
    <div className="max-w-2xl">
      <div className="flex items-center justify-between mb-6">
        <h1 className="text-xl font-semibold">System health</h1>
        <button
          type="button"
          onClick={() => {
            void api.refetch();
            void db.refetch();
          }}
          disabled={api.isFetching || db.isFetching}
          className="inline-flex items-center gap-2 rounded-md border border-slate-300 bg-white px-3 py-1.5 text-sm hover:bg-slate-50 disabled:opacity-50"
        >
          <RefreshCw size={14} aria-hidden="true" />
          Check again
        </button>
      </div>

      <div className="rounded-lg border border-slate-200 bg-white divide-y divide-slate-200">
        <HealthRow
          label="Backend API"
          endpoint="GET /health"
          isPending={api.isPending}
          ok={api.data?.status === "ok"}
          error={api.error?.message}
        />
        <HealthRow
          label="Database"
          endpoint="GET /health/db"
          isPending={db.isPending}
          ok={db.data?.status === "ok" && db.data.database === "connected"}
          error={db.error?.message}
        />
      </div>
    </div>
  );
}

interface HealthRowProps {
  label: string;
  endpoint: string;
  isPending: boolean;
  ok: boolean;
  error?: string;
}

function HealthRow({ label, endpoint, isPending, ok, error }: HealthRowProps) {
  let badge;
  if (isPending) badge = <StatusBadge tone="pending">Checking…</StatusBadge>;
  else if (ok) badge = <StatusBadge tone="ok">OK</StatusBadge>;
  else badge = <StatusBadge tone="error">Unavailable</StatusBadge>;

  return (
    <div className="flex items-center justify-between px-5 py-4">
      <div>
        <p className="text-sm font-medium">{label}</p>
        <p className="text-xs text-slate-500 font-mono">{endpoint}</p>
        {error && <p className="mt-1 text-xs text-red-700">{error}</p>}
      </div>
      {badge}
    </div>
  );
}
