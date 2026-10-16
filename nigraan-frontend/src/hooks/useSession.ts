import { useEffect } from "react";

import { useAppDispatch, useAppSelector } from "@/store";
import { authApi, useCurrentSessionQuery, useRefreshSessionMutation } from "@/store/api/authApi";
import { signedOut } from "@/store/authSlice";
import { mayHaveSession } from "@/store/csrf";

/** Refresh this long before the access cookie expires. */
const LEAD_MS = 60_000;
/** But never sooner than this after the last refresh, whatever the clock says. */
const MIN_DELAY_MS = 5_000;

/**
 * Ask the server, once on load, whether a session survives the reload.
 *
 * Until it answers the store says `checking`, and the routes wait rather than
 * guessing: a console that flashed the sign-in page before restoring the
 * session would look broken to an operator at the start of every shift.
 */
export function useSessionRestore(): void {
  const dispatch = useAppDispatch();
  const checking = useAppSelector((s) => s.auth.status === "checking");
  const epoch = useAppSelector((s) => s.auth.epoch);
  // Read once: whether this browser could hold a session at all decides
  // whether the server is asked.
  const possible = mayHaveSession();

  useEffect(() => {
    if (checking && !possible) dispatch(signedOut({ epoch }));
  }, [checking, possible, epoch, dispatch]);

  useCurrentSessionQuery(undefined, { skip: !checking || !possible });
}

/**
 * Refresh the session a minute before the access cookie runs out.
 *
 * The 401-and-retry path in the base query would also renew it, but only when
 * a request happens to fail; a console left on one screen for an hour makes
 * few requests, and its live socket needs a valid cookie the next time it
 * reconnects. Renewing ahead keeps both working.
 *
 * A refresh that fails is not trusted on its own: another tab may have renewed
 * the same session a moment earlier. Asking for the current session settles
 * it, and signs this tab out only if there truly is no session left.
 */
export function useSessionKeepAlive(): void {
  const dispatch = useAppDispatch();
  const status = useAppSelector((s) => s.auth.status);
  const expiresAt = useAppSelector((s) => s.auth.accessExpiresAt);
  const [refresh] = useRefreshSessionMutation();

  useEffect(() => {
    if (status !== "signedIn" || !expiresAt) return;
    const delay = Math.max(new Date(expiresAt).getTime() - Date.now() - LEAD_MS, MIN_DELAY_MS);
    const timer = window.setTimeout(() => {
      refresh()
        .unwrap()
        .catch(() => dispatch(authApi.endpoints.currentSession.initiate(undefined, { forceRefetch: true })));
    }, delay);
    return () => window.clearTimeout(timer);
  }, [status, expiresAt, refresh, dispatch]);
}
