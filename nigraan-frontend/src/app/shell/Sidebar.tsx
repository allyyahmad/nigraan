import {
  Activity,
  BarChart3,
  LayoutGrid,
  LogOut,
  Map,
  MessageSquareText,
  PanelLeftClose,
  PanelLeftOpen,
  ScanEye,
  Settings2,
  type LucideIcon,
} from "lucide-react";
import { useEffect, useState } from "react";
import { NavLink } from "react-router-dom";

import { ThemeToggle } from "@/app/theme/ThemeToggle";
import { AttentionCount, cx } from "@/design-system";
import { attentionLabel, useAdminAttention } from "@/domains/admin/attention";
import { useSignOutMutation } from "@/domains/auth/api";
import { useAppSelector } from "@/store";

import { ROLE_LABEL, screensFor, type ScreenPath } from "./screens";

const ICON: Record<ScreenPath, LucideIcon> = {
  "/operator": LayoutGrid,
  "/command": Map,
  "/analytics": BarChart3,
  "/admin": Settings2,
  "/assistant": MessageSquareText,
  "/status": Activity,
  "/incidents": LayoutGrid,
};

const STORAGE_KEY = "nigraan.sidebar";

function storedCollapsed(): boolean {
  try {
    return window.localStorage.getItem(STORAGE_KEY) === "collapsed";
  } catch {
    return false;
  }
}

/**
 * The screens this role may open, down the left edge, with the person signed in
 * and their sign-out at the foot. Icons and words together; collapsed, icons
 * alone with the words as each link's name and tooltip. The choice is a
 * per-browser convenience, kept in `localStorage`.
 */
export function Sidebar() {
  const user = useAppSelector((s) => s.auth.user);
  const [signOut] = useSignOutMutation();
  const attention = useAdminAttention(user?.role === "ADMIN");
  const [collapsed, setCollapsed] = useState(storedCollapsed);

  useEffect(() => {
    try {
      window.localStorage.setItem(STORAGE_KEY, collapsed ? "collapsed" : "open");
    } catch {
      /* storage unavailable: the choice lasts until reload */
    }
  }, [collapsed]);

  if (!user) return null;
  const Toggle = collapsed ? PanelLeftOpen : PanelLeftClose;

  return (
    <aside
      aria-label="Sidebar"
      className={cx(
        "flex h-full shrink-0 flex-col border-r border-line bg-panel transition-[width] duration-200 ease-out",
        collapsed ? "w-[60px]" : "w-[216px]",
      )}
    >
      <div
        className={cx(
          "flex h-14 items-center gap-2.5 border-b border-line",
          collapsed ? "justify-center" : "px-4",
        )}
      >
        <span
          aria-hidden
          className="grid size-8 shrink-0 place-items-center rounded-soft bg-action/15 text-action ring-1 ring-inset ring-action/30"
        >
          <ScanEye className="size-[18px]" />
        </span>
        {!collapsed && (
          <span className="min-w-0">
            <span className="block text-body font-semibold tracking-[0.02em]">Nigraan</span>
            <span className="block truncate text-caption text-ink-muted">Estate security</span>
          </span>
        )}
      </div>

      <nav aria-label="Screens" className="flex flex-1 flex-col gap-0.5 overflow-y-auto p-2">
        {screensFor(user.role)
          .filter((s) => s.nav !== false)
          .map((s) => {
            const Icon = ICON[s.path as ScreenPath];
            const count = s.path === "/admin" ? attention.total : 0;
            return (
              <NavLink
                key={s.path}
                to={s.path}
                title={collapsed ? s.label : undefined}
                className={({ isActive }) =>
                  cx(
                    "group relative flex h-9 items-center gap-3 rounded-soft text-label transition-colors",
                    "focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-[-2px] focus-visible:outline-focus",
                    collapsed ? "justify-center" : "px-3",
                    isActive
                      ? "bg-action/15 font-medium text-ink"
                      : "text-ink-muted hover:bg-raised hover:text-ink",
                  )
                }
              >
                {({ isActive }) => (
                  <>
                    {isActive && (
                      <span
                        aria-hidden
                        className="absolute inset-y-1.5 left-0 w-[3px] rounded-full bg-action"
                      />
                    )}
                    <Icon aria-hidden className={cx("size-[18px] shrink-0", isActive && "text-action")} />
                    {collapsed ? (
                      <span className="sr-only">{s.label}</span>
                    ) : (
                      <span className="flex-1">{s.label}</span>
                    )}
                    {count > 0 && (
                      <>
                        <AttentionCount
                          count={collapsed ? undefined : count}
                          className={collapsed ? "absolute right-2 top-2" : undefined}
                        />
                        <span className="sr-only">{attentionLabel(count, "thing")}</span>
                      </>
                    )}
                  </>
                )}
              </NavLink>
            );
          })}
      </nav>

      <div className="border-t border-line p-2">
        {!collapsed && (
          <div className="flex items-center gap-2.5 px-2 py-2">
            <span
              aria-hidden
              className="grid size-8 shrink-0 place-items-center rounded-full bg-raised text-label font-semibold text-ink"
            >
              {initials(user.full_name)}
            </span>
            <span className="min-w-0 flex-1">
              <span className="block truncate text-label font-medium">{user.full_name}</span>
              <span className="block truncate text-caption text-ink-muted">{ROLE_LABEL[user.role]}</span>
            </span>
          </div>
        )}
        <div className={cx("flex items-center gap-1", collapsed ? "flex-col" : "justify-between px-1")}>
          <ThemeToggle tip="above" />
          <button
            type="button"
            onClick={() => void signOut()}
            title={collapsed ? "Sign out" : undefined}
            className="inline-flex h-9 items-center gap-2 rounded-soft px-2.5 text-label text-ink-muted transition-colors hover:bg-raised hover:text-ink focus-visible:outline focus-visible:outline-2 focus-visible:outline-focus"
          >
            <LogOut aria-hidden className="size-4" />
            {collapsed ? <span className="sr-only">Sign out</span> : "Sign out"}
          </button>
          <button
            type="button"
            onClick={() => setCollapsed((c) => !c)}
            aria-label={collapsed ? "Expand the sidebar" : "Collapse the sidebar"}
            title={collapsed ? "Expand the sidebar" : "Collapse the sidebar"}
            className="inline-flex size-9 items-center justify-center rounded-soft text-ink-muted transition-colors hover:bg-raised hover:text-ink focus-visible:outline focus-visible:outline-2 focus-visible:outline-focus"
          >
            <Toggle aria-hidden className="size-4" />
          </button>
        </div>
      </div>
    </aside>
  );
}

function initials(name: string): string {
  const parts = name.trim().split(/\s+/);
  return ((parts[0]?.[0] ?? "") + (parts.length > 1 ? parts[parts.length - 1][0] : "")).toUpperCase();
}
