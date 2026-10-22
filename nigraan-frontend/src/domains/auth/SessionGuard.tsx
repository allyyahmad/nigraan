import { Clock } from "lucide-react";
import { useCallback, useEffect, useRef, useState } from "react";

import { pakistanTime } from "@/app/time";
import { Button, Dialog } from "@/design-system";
import { useAppDispatch, useAppSelector } from "@/store";
import { authApi, useReportActivityMutation, useSignOutMutation } from "./api";

/** At most one activity report a minute (FR-M01-17). */
const REPORT_EVERY_MS = 60_000;
/** Warned this long before an idle sign-out, and before the twelve-hour end. */
const IDLE_WARNING_MS = 60_000;
const LIMIT_WARNING_MS = 5 * 60_000;
/** What counts as the person doing something; a request the page makes never does. */
const INTERACTION = ["pointerdown", "keydown", "wheel", "touchstart"] as const;

/**
 * The session's two limits, as the page shows them (F2, scene 3; FR-M01-16,
 * FR-M01-17). The server enforces both on every request; this makes them
 * humane:
 *
 * - **Idle, for a desk role** (administrator, command, manager): a key press,
 *   click, touch or scroll is reported at most once a minute, which restarts
 *   the server's fifteen-minute clock. A minute before it runs out a dialog
 *   asks whether the person is still there; staying reports activity, and
 *   doing nothing lets the server end the session. Operators are exempt, so
 *   nothing here runs for them.
 * - **The twelve-hour end**, for everyone: a notice five minutes before.
 *
 * At either limit the page asks the server for the session rather than
 * trusting its own clock: another tab may have kept it alive, and if the
 * server has ended it the answer signs this page out and the sign-in page says
 * why.
 */
export function SessionGuard() {
  const dispatch = useAppDispatch();
  const signedIn = useAppSelector((s) => s.auth.status === "signedIn");
  const idleMinutes = useAppSelector((s) => s.auth.idleMinutes);
  const idleExpiresAt = useAppSelector((s) => s.auth.idleExpiresAt);
  const sessionEndsAt = useAppSelector((s) => s.auth.sessionEndsAt);
  const [report] = useReportActivityMutation();
  const [signOut] = useSignOutMutation();
  // Zero until the first interaction, which is then reported at once.
  const lastReport = useRef(0);
  const lastInteraction = useRef(0);
  // Each warning remembers the deadline it was raised for, so a deadline that
  // moves (activity reported, here or in another tab) clears it by itself.
  const [idleWarningFor, setIdleWarningFor] = useState<string | null>(null);
  const [limitNoticeFor, setLimitNoticeFor] = useState<string | null>(null);

  const askServer = useCallback(() => {
    dispatch(authApi.endpoints.currentSession.initiate(undefined, { forceRefetch: true }));
  }, [dispatch]);

  const reportNow = useCallback(() => {
    lastReport.current = Date.now();
    void report();
  }, [report]);

  // Interaction, reported at most once a minute.
  useEffect(() => {
    if (!signedIn || !idleMinutes) return;
    const onInteraction = () => {
      lastInteraction.current = Date.now();
      if (Date.now() - lastReport.current >= REPORT_EVERY_MS) reportNow();
    };
    for (const type of INTERACTION) window.addEventListener(type, onInteraction, { passive: true });
    return () => {
      for (const type of INTERACTION) window.removeEventListener(type, onInteraction);
    };
  }, [signedIn, idleMinutes, reportNow]);

  // The idle warning, then the server's word at the limit.
  useEffect(() => {
    if (!signedIn || !idleExpiresAt) return;
    const deadline = new Date(idleExpiresAt).getTime();
    const warn = window.setTimeout(
      () => {
        // Interaction the minute's throttle held back counts: report it instead of warning.
        if (lastInteraction.current > lastReport.current) reportNow();
        else setIdleWarningFor(idleExpiresAt);
      },
      Math.max(deadline - IDLE_WARNING_MS - Date.now(), 0),
    );
    const end = window.setTimeout(askServer, Math.max(deadline - Date.now() + 1000, 0));
    return () => {
      window.clearTimeout(warn);
      window.clearTimeout(end);
    };
  }, [signedIn, idleExpiresAt, askServer, reportNow]);

  // The twelve-hour notice, then the server's word at the end.
  useEffect(() => {
    if (!signedIn || !sessionEndsAt) return;
    const end = new Date(sessionEndsAt).getTime();
    const notice = window.setTimeout(
      () => setLimitNoticeFor(sessionEndsAt),
      Math.max(end - LIMIT_WARNING_MS - Date.now(), 0),
    );
    const ask = window.setTimeout(askServer, Math.max(end - Date.now() + 1000, 0));
    return () => {
      window.clearTimeout(notice);
      window.clearTimeout(ask);
    };
  }, [signedIn, sessionEndsAt, askServer]);

  if (!signedIn) return null;
  return (
    <>
      {idleExpiresAt && idleWarningFor === idleExpiresAt && (
        <IdleWarning
          deadline={new Date(idleExpiresAt)}
          minutes={idleMinutes ?? 15}
          onStay={() => {
            setIdleWarningFor(null);
            reportNow();
          }}
          onSignOut={() => void signOut()}
        />
      )}
      {sessionEndsAt && limitNoticeFor === sessionEndsAt && (
        <LimitNotice
          endsAt={new Date(sessionEndsAt)}
          onDismiss={() => setLimitNoticeFor(null)}
          onSignInAgain={() => void signOut()}
        />
      )}
    </>
  );
}

function useSecondsUntil(deadline: Date): number {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    const timer = window.setInterval(() => setNow(Date.now()), 1000);
    return () => window.clearInterval(timer);
  }, []);
  return Math.max(Math.ceil((deadline.getTime() - now) / 1000), 0);
}

function IdleWarning({
  deadline,
  minutes,
  onStay,
  onSignOut,
}: {
  deadline: Date;
  minutes: number;
  onStay: () => void;
  onSignOut: () => void;
}) {
  const seconds = useSecondsUntil(deadline);
  return (
    <Dialog
      open
      onOpenChange={(open) => !open && onStay()}
      title="Still there?"
      description={`Nothing has happened on this screen for ${minutes - 1} minutes, so for security you will be signed out.`}
    >
      <p className="font-data text-display tabular-nums" aria-live="polite">
        0:{String(seconds).padStart(2, "0")}
      </p>
      <div className="mt-6 flex justify-end gap-2">
        <Button onClick={onSignOut}>Sign out</Button>
        <Button variant="primary" onClick={onStay}>
          Stay signed in
        </Button>
      </div>
    </Dialog>
  );
}

function LimitNotice({
  endsAt,
  onDismiss,
  onSignInAgain,
}: {
  endsAt: Date;
  onDismiss: () => void;
  onSignInAgain: () => void;
}) {
  return (
    <div
      role="status"
      className="fixed bottom-4 left-1/2 z-40 flex w-[min(560px,calc(100vw-2rem))] -translate-x-1/2 items-start gap-3 rounded-soft bg-raised px-4 py-3 font-ui text-ink ring-1 ring-line-strong"
    >
      <Clock aria-hidden className="mt-0.5 size-4 shrink-0 text-sev-medium" />
      <div className="min-w-0 flex-1">
        <p className="text-label font-medium">
          Your session ends at {pakistanTime(endsAt).slice(0, 5)}, twelve hours after you signed in.
        </p>
        <p className="text-caption text-ink-muted">Sign in again then to carry on, or now if you prefer.</p>
      </div>
      <div className="flex shrink-0 gap-1">
        <Button size="sm" variant="quiet" onClick={onDismiss}>
          Got it
        </Button>
        <Button size="sm" onClick={onSignInAgain}>
          Sign in again
        </Button>
      </div>
    </div>
  );
}
