import { Clock3, Inbox } from "lucide-react";
import { Link, useLocation } from "react-router-dom";

import { pakistanTime, useNow } from "@/app/time";
import { cx } from "@/design-system";
import { useIncidentsQuery } from "@/domains/incidents/api";
import { SHOWN_PRIORITIES } from "@/domains/operator/queue";
import { useRealtimeStatus } from "@/realtime/useRealtime";
import { useAppSelector } from "@/store";

import { HOME_ROUTE_BY_ROLE, INCIDENT_ROLES, screenAt } from "./screens";

/**
 * The system-status header, on every signed-in screen (FR-M07-11): which
 * screen this is, the connection, the pending count and the time. The screens
 * and who is signed in are in the sidebar beside it; the partition banner it
 * also asks for sits directly beneath, in `SystemBanners`.
 */
export function StatusBar() {
  const user = useAppSelector((s) => s.auth.user);
  const { pathname } = useLocation();
  const { connected, state } = useRealtimeStatus();
  const seesIncidents = user ? INCIDENT_ROLES.has(user.role) : false;
  const { data: pending } = useIncidentsQuery(
    { status: ["PENDING_VERIFICATION"], priority: SHOWN_PRIORITIES, page_size: 1 },
    { skip: !seesIncidents },
  );
  if (!user) return null;
  const screen = screenAt(pathname);
  const waiting = pending?.total ?? 0;

  return (
    <header
      aria-label="System status"
      className="flex h-14 shrink-0 items-center gap-4 border-b border-line bg-canvas px-5"
    >
      <span className="text-body-lg font-semibold">{screen?.label ?? "Nigraan"}</span>

      <div className="ml-auto flex items-center gap-2 text-label">
        <span
          role="status"
          aria-live="polite"
          className={cx(
            "inline-flex h-8 items-center gap-2 rounded-full px-3 ring-1 ring-inset",
            connected
              ? "bg-cam-healthy/10 ring-cam-healthy/30"
              : state === "connecting"
                ? "bg-panel ring-line-strong text-ink-muted"
                : "bg-sev-medium/10 ring-sev-medium/40",
          )}
        >
          <span aria-hidden className="relative flex size-2">
            {connected && (
              <span className="absolute inline-flex size-full animate-ping rounded-full bg-cam-healthy opacity-60" />
            )}
            <span
              className={cx(
                "relative inline-flex size-2 rounded-full",
                connected ? "bg-cam-healthy" : state === "connecting" ? "bg-ink-muted" : "bg-sev-medium",
              )}
            />
          </span>
          {connected ? "Live" : state === "connecting" ? "Connecting" : "Reconnecting"}
        </span>

        {seesIncidents && (
          <Link
            to={HOME_ROUTE_BY_ROLE[user.role]}
            className="inline-flex h-8 items-center gap-2 rounded-full bg-panel px-3 ring-1 ring-inset ring-line transition-colors hover:bg-raised focus-visible:outline focus-visible:outline-2 focus-visible:outline-focus"
          >
            <Inbox aria-hidden className="size-4 text-ink-muted" />
            <span className="text-ink-muted">Pending</span>{" "}
            <span className={cx("font-semibold tabular-nums", waiting > 0 ? "text-ink" : "text-ink-muted")}>
              {pending ? waiting.toLocaleString("en-GB") : "…"}
            </span>
          </Link>
        )}

        <Clock />
      </div>
    </header>
  );
}

/** The time in Pakistan, 24-hour, to the second (FR-M07-11's "current timestamp"). */
function Clock() {
  const now = useNow();
  return (
    <span className="inline-flex h-8 items-center gap-2 rounded-full bg-panel px-3 ring-1 ring-inset ring-line">
      <Clock3 aria-hidden className="size-4 text-ink-muted" />
      <time dateTime={now.toISOString()} className="font-medium tabular-nums">
        {pakistanTime(now)}
      </time>
    </span>
  );
}
