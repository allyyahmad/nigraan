import type { FetchBaseQueryError, FetchBaseQueryMeta } from "@reduxjs/toolkit/query";

import { baseApi, isRefusal } from "@/store/baseApi";
import { activityReported, sessionStarted, signedOut } from "./authSlice";
import type { RootState } from "@/store";
import type {
  EnrolmentDone,
  EnrolmentStart,
  LinkInfo,
  LoginRequest,
  PasswordChange,
  PasswordFromLinkDone,
  SecondFactorStep,
  Session,
  SessionActivity,
} from "@/types";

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

/** Whether a sign-in answer is the session, or the second factor still to give. */
export function isSecondFactorStep(answer: Session | SecondFactorStep): answer is SecondFactorStep {
  return "step" in answer;
}

/** Every session answer updates the store the same way. */
async function storeSession(
  queryFulfilled: Promise<{ data: Session | SecondFactorStep }>,
  dispatch: (action: ReturnType<typeof sessionStarted> | ReturnType<typeof signedOut>) => unknown,
): Promise<void> {
  try {
    const { data } = await queryFulfilled;
    if (!isSecondFactorStep(data)) dispatch(sessionStarted(data));
  } catch {
    // A failed sign-in leaves the page signed out; the form shows the error.
  }
}

/** How often a page restoring its session asks again while the server does not answer. */
const RETRY_RESTORE_MS = 5_000;

export const authApi = baseApi.injectEndpoints({
  endpoints: (builder) => ({
    /**
     * The password. For an administrator or security command (FR-M01-12) the
     * answer is the step still to take, and a short-lived cookie holds the
     * half-finished sign-in until the code is given.
     */
    signIn: builder.mutation<Session | SecondFactorStep, LoginRequest>({
      query: (credentials) => ({ url: "/auth/session", method: "POST", body: credentials }),
      onQueryStarted: (_, { dispatch, queryFulfilled }) => storeSession(queryFulfilled, dispatch),
    }),

    /** An authenticator code or a recovery code; the session begins. */
    submitCode: builder.mutation<Session, { code: string }>({
      query: (body) => ({ url: "/auth/session/code", method: "POST", body }),
      onQueryStarted: (_, { dispatch, queryFulfilled }) => storeSession(queryFulfilled, dispatch),
      // Near the end the server says how many wrong codes are left before
      // codes pause, in a header beside its words.
      transformErrorResponse: (error, meta) => {
        const left = (meta as FetchBaseQueryMeta | undefined)?.response?.headers.get("X-Code-Tries-Left");
        return left === null || left === undefined ? error : { ...error, triesLeft: Number(left) };
      },
    }),

    /** A new authenticator secret, to scan or type in; nothing is kept yet. */
    startEnrolment: builder.mutation<EnrolmentStart, void>({
      query: () => ({ url: "/auth/session/enrol", method: "POST" }),
    }),

    /** The first code from it: kept, recovery codes shown once, session begins. */
    confirmEnrolment: builder.mutation<EnrolmentDone, { code: string }>({
      query: (body) => ({ url: "/auth/session/enrol/confirm", method: "POST", body }),
      async onQueryStarted(_, { dispatch, queryFulfilled }) {
        try {
          const { data } = await queryFulfilled;
          dispatch(sessionStarted(data.session));
        } catch {
          // The page shows the error and the person tries the next code.
        }
      },
    }),

    /** The person did something (FR-M01-17): the idle clock starts again. */
    reportActivity: builder.mutation<SessionActivity, void>({
      query: () => ({ url: "/auth/session/activity", method: "POST" }),
      async onQueryStarted(_, { dispatch, queryFulfilled }) {
        try {
          const { data } = await queryFulfilled;
          dispatch(activityReported(data));
        } catch {
          // Refused: the session guard asks for the session, which settles it.
        }
      },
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
        } catch (err) {
          // Signed out only when the server says so. Not answered (restarting,
          // or the network down) leaves the page as it is: the socket keeps
          // retrying, and a page still restoring asks again shortly.
          if (isRefusal((err as { error?: FetchBaseQueryError }).error)) {
            dispatch(signedOut({ epoch }));
          } else if ((getState() as RootState).auth.status === "checking") {
            window.setTimeout(
              () => dispatch(authApi.endpoints.currentSession.initiate(undefined, { forceRefetch: true })),
              RETRY_RESTORE_MS,
            );
          }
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
     * Email a link to choose a new password. The answer is the same whether or
     * not an account uses the address, so it says nothing about who has one.
     */
    forgotPassword: builder.mutation<{ detail: string }, { email: string }>({
      query: (body) => ({ url: "/auth/forgot-password", method: "POST", body }),
    }),

    /** Whether an emailed link still works, and whose it is (410 when not). */
    checkLink: builder.mutation<LinkInfo, { token: string }>({
      query: (body) => ({ url: "/auth/link", method: "POST", body }),
    }),

    /** Choose a password from an invitation or a reset link; every session ends. */
    passwordFromLink: builder.mutation<PasswordFromLinkDone, { token: string; new_password: string }>({
      query: (body) => ({ url: "/auth/reset-password", method: "POST", body }),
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
  useCheckLinkMutation,
  useForgotPasswordMutation,
  usePasswordFromLinkMutation,
  useConfirmEnrolmentMutation,
  useReportActivityMutation,
  useSignInMutation,
  useStartEnrolmentMutation,
  useSubmitCodeMutation,
  useCurrentSessionQuery,
  useRefreshSessionMutation,
  useSignOutMutation,
} = authApi;
