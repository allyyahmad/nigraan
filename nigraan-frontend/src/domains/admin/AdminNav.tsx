import { NavLink } from "react-router-dom";

import { AttentionCount, cx } from "@/design-system";

import { attentionLabel, useAdminAttention, type AdminAttention } from "./attention";

/**
 * The administrator's screens, under the Admin tab (FR-M13-16), in the order
 * the estate is set up and then run. A tab with something that needs the
 * administrator carries its count (`attention.ts`); with no overview page,
 * the counts are where an administrator looks first. Accounts is the first
 * tab and where `/admin` opens.
 */
const PAGES: {
  to: string;
  label: string;
  count?: (a: AdminAttention) => { value?: number; words: string } | null;
}[] = [
  {
    to: "/admin/accounts",
    label: "Accounts",
    count: (a) => ({ value: a.accounts, words: attentionLabel(a.accounts, "account") }),
  },
  {
    to: "/admin/cameras",
    label: "Cameras",
    count: (a) => ({ value: a.cameras, words: attentionLabel(a.cameras, "camera") }),
  },
  { to: "/admin/zones", label: "Zones" },
  { to: "/admin/ai", label: "AI settings" },
  {
    to: "/admin/system",
    label: "System",
    count: (a) => (a.uplinkDown ? { words: ", the internet link is down" } : null),
  },
  { to: "/admin/audit", label: "Audit log" },
];

export function AdminNav() {
  const attention = useAdminAttention();
  return (
    <nav aria-label="Administration" className="flex items-center gap-1 border-b border-line">
      {PAGES.map((p) => {
        const count = p.count?.(attention) ?? null;
        return (
          <NavLink
            key={p.to}
            to={p.to}
            className={({ isActive }) =>
              cx(
                "-mb-px flex items-center gap-1.5 border-b-2 px-3 pb-2.5 pt-1 text-label focus-visible:outline focus-visible:outline-2 focus-visible:outline-focus",
                isActive
                  ? "border-action font-medium text-ink"
                  : "border-transparent text-ink-muted hover:text-ink",
              )
            }
          >
            {p.label}
            {count && (
              <>
                <AttentionCount count={count.value} />
                <span className="sr-only">{count.words}</span>
              </>
            )}
          </NavLink>
        );
      })}
    </nav>
  );
}
