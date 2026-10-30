/**
 * What went wrong with a sign-in, in words a person at the console can act on.
 *
 * FR-M01-04's interface half: the progressive delay and the lockout are shown
 * plainly, with the time they end, rather than as a generic failure. Until F1
 * every refusal read "Sign in failed. Check your credentials.", because the
 * page looked for a `message` field and FastAPI sends `detail`.
 */

const LOCKED = "Account locked until ";

interface ApiError {
  status?: number | string;
  data?: { detail?: unknown };
}

export function signInError(err: unknown): string {
  const e = (err ?? {}) as ApiError;
  const detail = typeof e.data?.detail === "string" ? e.data.detail : "";

  if (e.status === 429) {
    return "Too many sign-in attempts from this network address. Wait a minute, then try again.";
  }
  if (e.status === 403 && detail.startsWith(LOCKED)) {
    const until = new Date(detail.slice(LOCKED.length));
    const at = Number.isNaN(until.getTime())
      ? "later"
      : until.toLocaleTimeString("en-GB", { timeZone: "Asia/Karachi", hour12: false });
    return `Sign-in is paused until ${at} after repeated wrong passwords. An administrator can unlock it sooner.`;
  }
  if (e.status === 403 && detail === "Account locked by an administrator") {
    return "An administrator has locked this account. Ask an administrator to unlock it.";
  }
  if (e.status === 403 && detail === "Account is disabled") {
    return "An administrator has deactivated this account. Ask an administrator to reactivate it.";
  }
  if (e.status === 401) return "Email or password is incorrect.";
  if (e.status === "FETCH_ERROR") {
    return "Cannot reach the Nigraan server. Check this computer's network connection.";
  }
  return "Sign-in failed. Try again.";
}
