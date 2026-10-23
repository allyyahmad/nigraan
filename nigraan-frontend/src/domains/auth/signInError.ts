/**
 * What went wrong with a sign-in, in one short line a person at the console
 * can act on.
 *
 * A locked account is refused in the words a wrong password gets (the server
 * answers both alike, O-29), so there is no "locked" message to show: the
 * page cannot tell, and saying it would tell anyone typing an email that the
 * account exists. Until F1 every refusal read "Sign in failed. Check your
 * credentials.", because the page looked for a `message` field and FastAPI
 * sends `detail`.
 */

export interface SignInProblem {
  message: string;
  /** The email or password was refused: the page marks both boxes. */
  credentials?: true;
}

interface ApiError {
  status?: number | string;
  data?: { detail?: unknown };
}

export function signInError(err: unknown): SignInProblem {
  const e = (err ?? {}) as ApiError;
  const detail = typeof e.data?.detail === "string" ? e.data.detail : "";

  if (e.status === 401) return { message: "Email or password is incorrect.", credentials: true };
  if (e.status === 429) {
    return { message: "Too many attempts from this computer. Wait a minute, then try again." };
  }
  if (e.status === 403 && detail === "Account is disabled") {
    return { message: "This account has been deactivated. Ask an administrator." };
  }
  if (e.status === "FETCH_ERROR") {
    return { message: "Cannot reach the Nigraan server. Check the network connection." };
  }
  return { message: "Sign-in failed. Try again." };
}

/** A field guard's account on the web console: right password, wrong place. */
export const FIELD_GUARD_PROBLEM: SignInProblem = {
  message: "Field guards sign in on the Nigraan mobile app.",
};
