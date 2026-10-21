import { useEffect, useState } from "react";
import { NavLink } from "react-router-dom";

import { ThemeToggle } from "@/app/theme/ThemeToggle";
import { Button, cx } from "@/design-system";
import { useSignOutMutation } from "@/domains/auth/api";
import { useIncidentsQuery } from "@/domains/incidents/api";
import { useRealtimeStatus } from "@/realtime/useRealtime";
import { useAppSelector } from "@/store";

import { INCIDENT_ROLES, ROLE_LABEL, screensFor } from "./screens";

/**
 * The system-status header, on every signed-in screen (FR-M07-11): the
 * connection, the screens this role may open, the pending count, the time and
 * who is signed in. The partition banner it also asks for sits directly
 * beneath, in `SystemBanners`, because a banner needs a full row to be read.
 */
export function StatusBar() {
  const user = useAppSelector((s) => s.auth.user);
  const { connected } = useRealtimeStatus();
  const [signOut] = useSignOutMutation();
  const seesIncidents = user ? INCIDENT_ROLES.has(user.role) : false;
  const { data: pending } = useIncidentsQuery(
    { status: "PENDING_VERIFICATION", page_size: 1 },
    { skip: !seesIncidents },
  );
  if (!user) return null;

  return (
    <header
      aria-label="System status"
      className="flex h-10 shrink-0 items-center gap-6 border-b border-line bg-canvas px-4"
    >
      <span className="text-label font-semibold tracking-[0.08em]">NIGRAAN</span>

      <nav aria-label="Screens" className="flex items-center gap-1">
        {screensFor(user.role).map((s) => (
          <NavLink
            key={s.path}
            to={s.path}
            className={({ isActive }) =>
              cx(
                "rounded-soft px-2.5 py-1 text-label focus-visible:outline focus-visible:outline-2 focus-visible:outline-focus",
                isActive ? "bg-raised font-medium text-ink" : "text-ink-muted hover:text-ink",
              )
            }
          >
            {s.label}
          </NavLink>
        ))}
      </nav>

      <div className="ml-auto flex items-center gap-5 text-label">
        <span role="status" aria-live="polite" className="flex items-center gap-1.5">
          <span
            aria-hidden
            className={cx("size-2 rounded-full", connected ? "bg-cam-healthy" : "bg-sev-medium")}
          />
          {connected ? "Live" : "Reconnecting"}
        </span>
        {seesIncidents && (
          <span>
            Pending <span className="font-medium tabular-nums">{pending?.total ?? "…"}</span>
          </span>
        )}
        <Clock />
        <span className="text-ink-muted">
          <span className="text-ink">{user.full_name}</span> · {ROLE_LABEL[user.role]}
        </span>
        <ThemeToggle />
        <Button size="sm" variant="quiet" onClick={() => void signOut()}>
          Sign out
        </Button>
      </div>
    </header>
  );
}

/** The time in Pakistan, 24-hour, to the second (FR-M07-11's "current timestamp"). */
function Clock() {
  const [now, setNow] = useState(() => new Date());
  useEffect(() => {
    const timer = window.setInterval(() => setNow(new Date()), 1000);
    return () => window.clearInterval(timer);
  }, []);
  return (
    <time dateTime={now.toISOString()} className="font-data tabular-nums">
      {now.toLocaleTimeString("en-GB", { timeZone: "Asia/Karachi", hour12: false })}
    </time>
  );
}
