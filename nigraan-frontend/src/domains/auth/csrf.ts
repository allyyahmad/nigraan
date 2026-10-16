/**
 * The CSRF cookie, read from the page (FR-M01-09).
 *
 * Readable on purpose (see the backend's `app/auth/cookies.py`): after a
 * reload it is the only copy of the token the page must echo to restore its
 * session. Its presence is also the page's one hint that a session may exist,
 * since the other two cookies are `HttpOnly` and invisible here.
 */

const CSRF_COOKIE = "nigraan_csrf";

export function csrfFromCookie(): string | null {
  const match = document.cookie.split("; ").find((c) => c.startsWith(`${CSRF_COOKIE}=`));
  return match ? decodeURIComponent(match.slice(CSRF_COOKIE.length + 1)) : null;
}

/**
 * False when this browser certainly holds no session: sign-out expires the CSRF
 * cookie with the others, and it lives exactly as long as the refresh token.
 * Asking the server in that case would spend three requests of the per-IP auth
 * budget (FR-M01-04) to learn nothing.
 */
export function mayHaveSession(): boolean {
  return csrfFromCookie() !== null;
}
