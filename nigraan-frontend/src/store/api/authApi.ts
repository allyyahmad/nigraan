import { baseApi } from "../baseApi";
import type { LoginRequest, TokenPair, User } from "../../types";

/**
 * M01 auth endpoints, against the real API.
 *
 * **Login returns tokens and no user**, so `useMeQuery` follows it. That is the
 * contract rather than an omission: the role gating every surface is read from
 * the database row on each request, so a token minted before a demotion cannot
 * carry the stale role around inside a cached login response (FR-M01-14).
 */
export const authApi = baseApi.injectEndpoints({
  endpoints: (builder) => ({
    login: builder.mutation<TokenPair, LoginRequest>({
      query: (credentials) => ({ url: "/auth/login", method: "POST", body: credentials }),
    }),

    me: builder.query<User, void>({
      query: () => "/auth/me",
      providesTags: ["User"],
    }),

    /**
     * Ends the session **server-side**, not just in this tab.
     *
     * Clearing local state alone would leave the refresh token live for seven
     * days and any open socket connected. Logout is a revocation.
     */
    logout: builder.mutation<void, { refresh_token: string }>({
      query: (body) => ({ url: "/auth/logout", method: "POST", body }),
    }),
  }),
});

export const { useLoginMutation, useMeQuery, useLazyMeQuery, useLogoutMutation } = authApi;
