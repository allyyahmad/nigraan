import { NavLink } from "react-router-dom";

import { cx } from "@/design-system";

/**
 * The administrator's screens, under the Admin tab (FR-M13-16). Each F2 step
 * adds its screen here as it is built: cameras, zones, AI settings, running
 * the estate.
 */
const PAGES = [
  { to: "/admin", label: "Overview", end: true },
  { to: "/admin/accounts", label: "Accounts", end: false },
  { to: "/admin/cameras", label: "Cameras", end: false },
  { to: "/admin/zones", label: "Zones", end: false },
  { to: "/admin/ai", label: "AI settings", end: false },
  { to: "/admin/system", label: "System", end: false },
  { to: "/admin/audit", label: "Audit log", end: false },
] as const;

export function AdminNav() {
  return (
    <nav aria-label="Administration" className="flex items-center gap-1 border-b border-line">
      {PAGES.map((p) => (
        <NavLink
          key={p.to}
          to={p.to}
          end={p.end}
          className={({ isActive }) =>
            cx(
              "-mb-px border-b-2 px-3 pb-2.5 pt-1 text-label focus-visible:outline focus-visible:outline-2 focus-visible:outline-focus",
              isActive
                ? "border-ink font-medium text-ink"
                : "border-transparent text-ink-muted hover:text-ink",
            )
          }
        >
          {p.label}
        </NavLink>
      ))}
    </nav>
  );
}
