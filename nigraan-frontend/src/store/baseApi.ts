import {
  createApi,
  fetchBaseQuery,
  type BaseQueryFn,
  type FetchArgs,
  type FetchBaseQueryError,
} from "@reduxjs/toolkit/query/react";

import type { AccessTokenResponse } from "../types";
import { logout, tokenRefreshed } from "./authSlice";
import type { RootState } from "./index";

/**
 * The single RTK Query base API.
 *
 * **There is no mock path any more.** Until Phase 2.5 this file chose between
 * fixtures and the API on `VITE_USE_MOCKS`, which defaulted to *true* — so no
 * request had ever left the browser, and the base URL was missing `/api/v1`
 * without anybody noticing (D34). A toggle that is never flipped is not a
 * safety net; it is an untested second code path that quietly becomes the only
 * one anybody runs.
 */

const rawBaseQuery = fetchBaseQuery({
  // The API mounts every router under `/api/v1` (backend `app/main.py`).
  baseUrl: import.meta.env.VITE_API_URL ?? "http://localhost:8000/api/v1",
  prepareHeaders: (headers, { getState }) => {
    const token = (getState() as RootState).auth.accessToken;
    if (token) headers.set("Authorization", `Bearer ${token}`);
    return headers;
  },
});

/**
 * A single in-flight refresh, shared by every request that hits a 401 at once.
 *
 * Without this, a dashboard that fires six queries on mount sends six refreshes
 * the moment the access token expires. Five of them lose: refresh tokens
 * **rotate**, so the first response invalidates the token the other five are
 * still holding, and the user is logged out during a routine token renewal.
 */
let refreshInFlight: Promise<string | null> | null = null;

async function refreshAccessToken(
  api: Parameters<BaseQueryFn>[1],
  extraOptions: object,
): Promise<string | null> {
  const state = api.getState() as RootState;
  const refreshToken = state.auth.refreshToken;
  if (!refreshToken) return null;

  const result = await rawBaseQuery(
    { url: "/auth/refresh", method: "POST", body: { refresh_token: refreshToken } },
    api,
    extraOptions,
  );

  if (result.error) return null;
  const { access_token } = result.data as AccessTokenResponse;
  api.dispatch(tokenRefreshed(access_token));
  return access_token;
}

/**
 * `401 → refresh → retry once`.
 *
 * Access tokens live fifteen minutes and a night shift is eight hours, so this
 * path runs roughly thirty times a shift. It has to be invisible.
 *
 * **Retries exactly once.** A second 401 after a successful refresh means the
 * session is genuinely gone — revoked, deactivated, role changed (FR-M01-13) —
 * and retrying again would loop against a server that is deliberately refusing.
 */
export const baseQueryWithReauth: BaseQueryFn<string | FetchArgs, unknown, FetchBaseQueryError> = async (
  args,
  api,
  extraOptions,
) => {
  let result = await rawBaseQuery(args, api, extraOptions);

  if (result.error?.status !== 401) return result;

  // Never try to refresh the refresh call itself.
  const url = typeof args === "string" ? args : args.url;
  if (url.includes("/auth/refresh") || url.includes("/auth/login")) return result;

  if (!refreshInFlight) {
    refreshInFlight = refreshAccessToken(api, extraOptions ?? {}).finally(() => {
      refreshInFlight = null;
    });
  }
  const fresh = await refreshInFlight;

  if (!fresh) {
    // The session is over. Clearing it here rather than leaving a dead token in
    // place means the next render redirects to login instead of retrying
    // forever against a 401.
    api.dispatch(logout());
    return result;
  }

  result = await rawBaseQuery(args, api, extraOptions);
  if (result.error?.status === 401) api.dispatch(logout());
  return result;
};

export const baseApi = createApi({
  reducerPath: "api",
  baseQuery: baseQueryWithReauth,
  tagTypes: [
    "Incident",
    "IncidentEvents",
    "Camera",
    "User",
    "Notification",
    "Evidence",
    "Trail",
    "Zone",
    "Funnel",
    // FR-M08-02's on-duty badges and FR-M08-04's nearest-guard pre-selection.
    "Guard",
  ],
  endpoints: () => ({}),
});
