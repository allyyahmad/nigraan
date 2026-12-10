import {
  createApi,
  fetchBaseQuery,
  type BaseQueryFn,
  type FetchArgs,
  type FetchBaseQueryError,
} from "@reduxjs/toolkit/query/react";

import type { Session } from "../types";
import { SESSION_END_DETAIL, sessionEnded, sessionStarted, signedOut } from "@/domains/auth/authSlice";
import { csrfFromCookie } from "@/domains/auth/csrf";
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
 *
 * **Same origin, cookies, CSRF (NFR-SEC-4, FR-M01-09).** The page calls its
 * own origin's `/api/v1`, which the dev server (and, in deployment, the
 * reverse proxy) forwards to the API. The session's `HttpOnly` cookies then
 * travel by themselves as first-party cookies, and no token ever passes
 * through script. Every state-changing request echoes the CSRF token in
 * `X-CSRF-Token`, added here so no call site can forget it.
 */

const UNSAFE = new Set(["POST", "PUT", "PATCH", "DELETE"]);

/**
 * Query parameters as the API reads them: a list repeats its key
 * (`status=VERIFIED&status=DISPATCHED`), where `URLSearchParams` would join it
 * into one comma-separated value the server refuses; an absent value is left
 * out rather than sent as the word "undefined".
 */
export function serializeParams(params: Record<string, unknown>): string {
  const out = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value === undefined || value === null) continue;
    for (const one of Array.isArray(value) ? value : [value]) out.append(key, String(one));
  }
  return out.toString();
}

const rawBaseQuery = fetchBaseQuery({
  baseUrl: import.meta.env.VITE_API_URL ?? "/api/v1",
  credentials: "include",
  paramsSerializer: serializeParams,
});

const baseQueryWithCsrf: BaseQueryFn<string | FetchArgs, unknown, FetchBaseQueryError> = (
  args,
  api,
  extra,
) => {
  const request: FetchArgs = typeof args === "string" ? { url: args } : args;
  if (!UNSAFE.has((request.method ?? "GET").toUpperCase())) return rawBaseQuery(request, api, extra);

  const token = (api.getState() as RootState).auth.csrfToken ?? csrfFromCookie();
  const headers = new Headers(request.headers as HeadersInit | undefined);
  if (token) headers.set("X-CSRF-Token", token);
  return rawBaseQuery({ ...request, headers }, api, extra);
};

/**
 * Whether the server answered and said no (4xx), as against not answering at
 * all: a dropped connection, a timeout, or the proxy's 502/503/504 while the
 * API restarts.
 *
 * **Only a refusal ends a session.** Treating "no answer" as "no session"
 * signed an operator out of the console every time the API restarted, though
 * their session, kept in Redis, was intact; command then had to type a
 * password and an authenticator code to see the estate again.
 */
export function isRefusal(error: FetchBaseQueryError | undefined): boolean {
  return typeof error?.status === "number" && error.status >= 400 && error.status < 500;
}

type RefreshOutcome = "renewed" | "refused" | "unreachable";

/**
 * A single in-flight refresh, shared by every request that hits a 401 at once.
 *
 * Without this, a dashboard that fires six queries on mount sends six refreshes
 * the moment the access cookie expires. Refresh tokens **rotate**, and since F1
 * the server treats a rotated token presented again as theft once a short grace
 * window has passed, so concurrent refreshes from one tab are worse than
 * wasteful.
 */
let refreshInFlight: Promise<RefreshOutcome> | null = null;

async function refreshSession(
  api: Parameters<BaseQueryFn>[1],
  extraOptions: object,
): Promise<RefreshOutcome> {
  // Without a CSRF token there is no session to refresh, and the request would
  // only spend the per-IP auth budget (FR-M01-04) on a certain 403.
  if (!(api.getState() as RootState).auth.csrfToken && !csrfFromCookie()) return "refused";

  const result = await baseQueryWithCsrf({ url: "/auth/session/refresh", method: "POST" }, api, extraOptions);
  if (!result.error) {
    api.dispatch(sessionStarted(result.data as Session));
    return "renewed";
  }
  if (!isRefusal(result.error)) return "unreachable";
  // "Already used" means another tab refreshed with the same cookie a moment
  // earlier and won: the browser already holds the successor. Ask before
  // giving up; any other refusal is final. A session past one of its limits
  // (FR-M01-16/17) says which, for the sign-in page to tell the person.
  const detail = (result.error.data as { detail?: unknown } | undefined)?.detail;
  const ended = typeof detail === "string" ? SESSION_END_DETAIL[detail] : undefined;
  if (ended) api.dispatch(sessionEnded(ended));
  if (detail !== "Refresh token already used") return "refused";
  const current = await rawBaseQuery("/auth/session", api, extraOptions);
  if (current.error) return isRefusal(current.error) ? "refused" : "unreachable";
  api.dispatch(sessionStarted(current.data as Session));
  return "renewed";
}

/** Calls that must never trigger a refresh themselves: signing in, refreshing, signing out. */
function isSessionWrite(args: string | FetchArgs): boolean {
  if (typeof args === "string") return false;
  const method = (args.method ?? "GET").toUpperCase();
  return args.url.startsWith("/auth/session") && method !== "GET";
}

/**
 * `401 → refresh → retry once`.
 *
 * Access cookies live fifteen minutes and a night shift is eight hours. The
 * page also refreshes ahead of expiry (`useSessionKeepAlive`), so this path is
 * the backstop rather than the routine.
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
  const epoch = (api.getState() as RootState).auth.epoch;
  let result = await baseQueryWithCsrf(args, api, extraOptions);
  if (result.error?.status !== 401 || isSessionWrite(args)) return result;

  if (!refreshInFlight) {
    refreshInFlight = refreshSession(api, extraOptions ?? {}).finally(() => {
      refreshInFlight = null;
    });
  }

  const outcome = await refreshInFlight;
  // Not answered: the session may well be fine; the request fails, the page stays.
  if (outcome === "unreachable") return result;
  if (outcome === "refused") {
    api.dispatch(signedOut({ epoch }));
    return result;
  }

  result = await baseQueryWithCsrf(args, api, extraOptions);
  if (result.error?.status === 401) api.dispatch(signedOut({ epoch }));
  return result;
};

export const baseApi = createApi({
  reducerPath: "api",
  baseQuery: baseQueryWithReauth,
  tagTypes: [
    "Incident",
    "IncidentEvents",
    "Camera",
    "Notification",
    "Evidence",
    "Trail",
    "Zone",
    "Funnel",
    // FR-M08-02's on-duty badges and FR-M08-04's nearest-guard pre-selection.
    "Guard",
    // B12's partition signal, refetched when the socket says it changed.
    "System",
    // B2's accounts.
    "Account",
    // FR-M13-05's AI configuration.
    "AIConfig",
    // FR-M13-06's audit log.
    "Audit",
    // FR-M12-08's hourly usage, refreshed after each question.
    "Assistant",
  ],
  endpoints: () => ({}),
});
