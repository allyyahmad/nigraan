import { createApi, fetchBaseQuery } from "@reduxjs/toolkit/query/react";
import type { RootState } from "./index";

/**
 * Single RTK Query base API for the entire app.
 *
 * All feature endpoints (auth, incidents, cameras, users, evidence, etc.)
 * inject into this one slice via `baseApi.injectEndpoints` — see
 * `store/api/*.ts`. Cache tags below are the canonical invalidation targets
 * for Socket.IO event handlers.
 */
export const baseApi = createApi({
  reducerPath: "api",
  baseQuery: fetchBaseQuery({
    // The API mounts every router under `/api/v1` (backend `app/main.py`).
    // The prefix belongs here rather than in each endpoint's `url`, and it
    // was missing entirely until the demo script tried to sign in for real:
    // `VITE_USE_MOCKS` defaults to **true**, so no request had ever left the
    // browser to prove the path wrong.
    baseUrl: import.meta.env.VITE_API_URL ?? "http://localhost:8000/api/v1",
    prepareHeaders: (headers, { getState }) => {
      const token = (getState() as RootState).auth.accessToken;
      if (token) headers.set("Authorization", `Bearer ${token}`);
      return headers;
    },
  }),
  tagTypes: ["Incident", "Camera", "User", "Notification", "Evidence", "Trail"],
  endpoints: () => ({}),
});
