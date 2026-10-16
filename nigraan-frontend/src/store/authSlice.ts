import { createSlice, type PayloadAction } from "@reduxjs/toolkit";

import type { Session, User } from "../types";

/**
 * The web session, as the page knows it (NFR-SEC-4, O-19).
 *
 * **No tokens.** Until F1 this slice held the access and refresh tokens and
 * mirrored them into `localStorage`, where any script on the page could read
 * them: one XSS and the session left with the attacker. The tokens are now
 * `HttpOnly` cookies the page cannot see, and this holds only what it needs:
 * who is signed in, the CSRF token to echo on state-changing requests, and
 * when the access cookie runs out, so the page can refresh before it does.
 *
 * **`checking` until the server answers.** A reload cannot know from memory
 * whether a session survives, so the app asks (`GET /auth/session`) before it
 * decides between the console and the sign-in page.
 */

export type SessionStatus = "checking" | "signedIn" | "signedOut";

interface AuthState {
  status: SessionStatus;
  user: User | null;
  csrfToken: string | null;
  accessExpiresAt: string | null;
  /**
   * Bumped by every session answer. A request that fails reports the epoch it
   * started under, and its "signed out" is ignored if a session has started
   * since: found in the browser tests, where the reload check of a signed-out
   * page finished after a quick sign-in and signed the new session straight
   * back out.
   */
  epoch: number;
}

const initialState: AuthState = {
  status: "checking",
  user: null,
  csrfToken: null,
  accessExpiresAt: null,
  epoch: 0,
};

const authSlice = createSlice({
  name: "auth",
  initialState,
  reducers: {
    /** A sign-in, a refresh or a restored session: all three answer with a `Session`. */
    sessionStarted(state, action: PayloadAction<Session>) {
      state.status = "signedIn";
      state.user = action.payload.user;
      state.csrfToken = action.payload.csrf_token;
      state.accessExpiresAt = action.payload.access_expires_at;
      state.epoch += 1;
    },
    /**
     * With an `epoch`, a failure reported by a request: applied only if no
     * session has started since that request did. Without one, the user's own
     * sign-out, which always applies.
     */
    signedOut(state, action: PayloadAction<{ epoch: number } | undefined>) {
      if (action.payload !== undefined && action.payload.epoch !== state.epoch) return;
      state.status = "signedOut";
      state.user = null;
      state.csrfToken = null;
      state.accessExpiresAt = null;
    },
  },
});

export const { sessionStarted, signedOut } = authSlice.actions;
export default authSlice.reducer;

/**
 * Delete the tokens an older build left in `localStorage`. A browser that ran
 * it still holds a refresh token there, readable by script, for up to seven
 * days; the new build never reads it, so nothing would ever clear it.
 */
export function forgetLegacyTokens(): void {
  try {
    window.localStorage.removeItem("nigraan.auth");
  } catch {
    // Storage unavailable (private mode, tests): there is nothing to forget.
  }
}
