import { CircleDashed, History, LoaderCircle, TriangleAlert, WifiOff, type LucideIcon } from "lucide-react";
import type { ReactNode } from "react";

import { cx } from "../cx";

export type DataState = "empty" | "loading" | "error" | "stale" | "offline";

const STATES: Record<DataState, { icon: LucideIcon; tone: string; spin?: boolean }> = {
  empty: { icon: CircleDashed, tone: "text-ink-muted" },
  loading: { icon: LoaderCircle, tone: "text-ink-muted", spin: true },
  error: { icon: TriangleAlert, tone: "text-sev-high" },
  stale: { icon: History, tone: "text-sev-medium" },
  offline: { icon: WifiOff, tone: "text-ink-muted" },
};

interface StateBlockProps {
  state: DataState;
  title: string;
  children?: ReactNode;
  action?: ReactNode;
  className?: string;
}

/**
 * The five states every data surface ships with (FRONTEND_PLAN §4: "real data
 * only"). Built once, here, so no screen improvises its own empty state — and
 * so "nothing to show" never looks the same as "could not load", which is the
 * difference between a quiet night and a broken console.
 *
 * Loading is a small spinner and a sentence, not a shimmering skeleton: a
 * shimmer is decorative motion, and this system spends motion only on state
 * change.
 */
export function StateBlock({ state, title, children, action, className }: StateBlockProps) {
  const s = STATES[state];
  const Icon = s.icon;
  return (
    <div
      role={state === "error" ? "alert" : "status"}
      className={cx("flex flex-col items-center gap-2 px-6 py-8 text-center", className)}
    >
      <Icon
        aria-hidden
        className={cx("size-5", s.tone, s.spin && "animate-spin [animation-duration:1.6s]")}
        strokeWidth={1.75}
      />
      <p className="text-body font-medium text-ink">{title}</p>
      {children && <p className="max-w-sm text-label text-ink-muted">{children}</p>}
      {action && <div className="pt-1">{action}</div>}
    </div>
  );
}
