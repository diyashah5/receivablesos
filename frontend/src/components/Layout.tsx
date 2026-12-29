import { NavLink, Outlet } from "react-router";
import { Activity, FileUp, LayoutDashboard, ListChecks, History } from "lucide-react";
import type { LucideIcon } from "lucide-react";

interface NavItem {
  label: string;
  to?: string; // no "to" = screen not built yet
  icon: LucideIcon;
}

// Future screens are listed but disabled, so nobody mistakes them for
// working features.
const NAV_ITEMS: NavItem[] = [
  { label: "System health", to: "/health", icon: Activity },
  { label: "Dashboard", icon: LayoutDashboard },
  { label: "Imports", to: "/imports", icon: FileUp },
  { label: "Reconciliation", to: "/reconciliation", icon: ListChecks },
  { label: "Audit history", to: "/audit", icon: History },
];

export default function Layout() {
  return (
    <div className="flex min-h-screen">
      <aside className="w-60 shrink-0 border-r border-slate-200 bg-white">
        <div className="px-5 py-4 border-b border-slate-200">
          <p className="text-base font-semibold">ReceivablesOS</p>
          <p className="text-xs text-slate-500">Receivables workbench</p>
        </div>
        <nav className="p-3 space-y-1">
          {NAV_ITEMS.map(({ label, to, icon: Icon }) =>
            to ? (
              <NavLink
                key={label}
                to={to}
                className={({ isActive }) =>
                  `flex items-center gap-2 rounded-md px-3 py-2 text-sm ${
                    isActive
                      ? "bg-slate-100 font-medium text-slate-900"
                      : "text-slate-600 hover:bg-slate-50"
                  }`
                }
              >
                <Icon size={16} aria-hidden="true" />
                {label}
              </NavLink>
            ) : (
              <span
                key={label}
                className="flex items-center gap-2 rounded-md px-3 py-2 text-sm text-slate-400 cursor-not-allowed"
                title="Not built yet"
                aria-disabled="true"
              >
                <Icon size={16} aria-hidden="true" />
                {label}
                <span className="ml-auto text-[10px] uppercase">soon</span>
              </span>
            ),
          )}
        </nav>
      </aside>
      <main className="flex-1 p-8">
        <Outlet />
      </main>
    </div>
  );
}
