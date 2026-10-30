import { AlarmClock, BellOff, TriangleAlert, UserCheck, UserX, WifiOff, type LucideIcon } from "lucide-react";
import type { ReactNode } from "react";

import { cx } from "../cx";

export type BannerKind =
  "partition" | "unassignable" | "notification-failed" | "high-alert" | "unattended" | "auto-assigned";

const KINDS: Record<
  BannerKind,
  { icon: LucideIcon; bar: string; icon_: string; live: "polite" | "assertive" }
> = {
  // A system state, not a severity: calm, persistent, neutral.
  partition: { icon: WifiOff, bar: "bg-ink-muted", icon_: "text-ink-muted", live: "polite" },
  // Something needs a person: HIGH's hue, because it is HIGH's urgency.
  unassignable: { icon: UserX, bar: "bg-sev-high", icon_: "text-sev-high", live: "assertive" },
  "notification-failed": { icon: BellOff, bar: "bg-sev-high", icon_: "text-sev-high", live: "assertive" },
  // FR-M07-03: HIGH is a prominent banner, never a modal. CRITICAL is never a banner.
  "high-alert": { icon: TriangleAlert, bar: "bg-sev-high", icon_: "text-sev-high", live: "assertive" },
  // FR-M06-04: an alert nobody has looked at in a minute. HIGH's urgency.
  unattended: { icon: AlarmClock, bar: "bg-sev-high", icon_: "text-sev-high", live: "assertive" },
  // FR-M06-04a: the system dispatched what nobody did. Information, not alarm.
  "auto-assigned": { icon: UserCheck, bar: "bg-ink-muted", icon_: "text-ink-muted", live: "polite" },
};

interface BannerProps {
  kind: BannerKind;
  title: string;
  children?: ReactNode;
  action?: ReactNode;
}

/**
 * Persistent, full-width strips for states the operator must not miss but
 * need not stop for: the link being down (NFR-PART-3), an incident nobody can
 * be dispatched to (FR-M06-04b), notifications that failed (FR-M06-11), and a
 * HIGH alert (FR-M07-03). A 3px bar on the leading edge carries the meaning;
 * the strip itself stays neutral so four of them stacked do not shout.
 */
export function Banner({ kind, title, children, action }: BannerProps) {
  const k = KINDS[kind];
  const Icon = k.icon;
  return (
    <div
      role={k.live === "assertive" ? "alert" : "status"}
      aria-live={k.live}
      className="relative flex items-center gap-3 overflow-hidden rounded-soft bg-panel py-2 pl-4 pr-2 ring-1 ring-inset ring-line"
    >
      <span aria-hidden className={cx("absolute inset-y-0 left-0 w-[3px]", k.bar)} />
      <Icon aria-hidden className={cx("size-4 shrink-0", k.icon_)} strokeWidth={2} />
      <div className="min-w-0 flex-1">
        <p className="text-label font-medium text-ink">{title}</p>
        {children && <p className="text-caption text-ink-muted">{children}</p>}
      </div>
      {action}
    </div>
  );
}
