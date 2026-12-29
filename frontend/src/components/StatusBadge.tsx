interface StatusBadgeProps {
  tone: "ok" | "error" | "pending";
  children: React.ReactNode;
}

const TONES = {
  ok: "bg-emerald-50 text-emerald-700 ring-emerald-200",
  error: "bg-red-50 text-red-700 ring-red-200",
  pending: "bg-slate-100 text-slate-600 ring-slate-200",
};

// Small reusable label for statuses; reused by later screens.
export default function StatusBadge({ tone, children }: StatusBadgeProps) {
  return (
    <span
      className={`inline-flex items-center rounded-full px-2.5 py-0.5 text-xs font-medium ring-1 ring-inset ${TONES[tone]}`}
    >
      {children}
    </span>
  );
}
