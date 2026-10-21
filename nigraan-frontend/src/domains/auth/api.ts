import { baseApi } from "@/store/baseApi";
import { sessionStarted, signedOut } from "./authSlice";
import type { RootState } from "@/store";
import type { LoginRequest, PasswordChange, Session } from "@/types";

/**
 * M01's web session, against the real API (NFR-SEC-4).
 *
 * Signing in, restoring and refreshing all answer with a `Session`: the user,
 * the CSRF token and the access expiry. The tokens themselves are `HttpOnly`
 * cookies the browser keeps and this code never sees.
 *
 * The role gating every surface is read from the database row on each request,
 * so a role in a cached session cannot outlive a demotion (FR-M01-14); the
 * session's `user` is for display and routing, not authorisation.
 */

/** Every session answer updates the store the same way. */
async function storeSession(
  queryFulfilled: Promise<{ data: Session }>,
  dispatch: (action: ReturnType<typeof sessionStarted> | ReturnType<typeof signedOut>) => unknown,
): Promise<void> {
  try {
    const { data } = await queryFulfilled;
    dispatch(sessionStarted(data));
  } catch {
    // A failed sign-in leaves the page signed out; the form shows the error.
  }
}

export const authApi = baseApi.injectEndpoints({
  endpoints: (builder) => ({
    signIn: builder.mutation<Session, LoginRequest>({
      query: (credentials) => ({ url: "/auth/session", method: "POST", body: credentials }),
      onQueryStarted: (_, { dispatch, queryFulfilled }) => storeSession(queryFulfilled, dispatch),
    }),

    /**
     * The session a reload interrupted. A 401 here sends the base query through
     * one refresh before it gives up, so an expired access cookie with a live
     * refresh cookie restores silently.
     */
    currentSession: builder.query<Session, void>({
      query: () => "/auth/session",
      async onQueryStarted(_, { dispatch, getState, queryFulfilled }) {
        const epoch = (getState() as RootState).auth.epoch;
        try {
          const { data } = await queryFulfilled;
          dispatch(sessionStarted(data));
        } catch {
          dispatch(signedOut({ epoch }));
        }
      },
    }),

    refreshSession: builder.mutation<Session, void>({
      query: () => ({ url: "/auth/session/refresh", method: "POST" }),
      onQueryStarted: (_, { dispatch, queryFulfilled }) => storeSession(queryFulfilled, dispatch),
    }),

    /**
     * A new password (FR-M01-19, FR-M01-18). The server ends every other
     * session the person has and answers with a fresh one for this page.
     */
    changePassword: builder.mutation<Session, PasswordChange>({
      query: (body) => ({ url: "/auth/session/password", method: "POST", body }),
      onQueryStarted: (_, { dispatch, queryFulfilled }) => storeSession(queryFulfilled, dispatch),
    }),

    /**
     * Ends the session **server-side**, not just in this tab.
     *
     * Clearing local state alone left the refresh token live for seven days,
     * which is what sign-out did until F1. The server revokes it and expires
     * the cookies; the page is signed out whether or not that call succeeds.
     */
    signOut: builder.mutation<void, void>({
      query: () => ({ url: "/auth/session", method: "DELETE" }),
      async onQueryStarted(_, { dispatch, queryFulfilled }) {
        try {
          await queryFulfilled;
        } finally {
          dispatch(signedOut());
          dispatch(baseApi.util.resetApiState());
        }
      },
    }),
  }),
});

export const {
  useChangePasswordMutation,
  useSignInMutation,
  useCurrentSessionQuery,
  useRefreshSessionMutation,
  useSignOutMutation,
} = authApi;
