import { createApi, fetchBaseQuery } from '@reduxjs/toolkit/query/react';
import type { RootState } from './index';

/**
 * Single RTK Query base API for the entire app.
 *
 * All feature endpoints (auth, incidents, cameras, users, evidence, etc.)
 * inject into this one slice via `baseApi.injectEndpoints` — see
 * `store/api/*.ts`. Cache tags below are the canonical invalidation targets
 * for Socket.IO event handlers.
 */
export const baseApi = createApi({
  reducerPath: 'api',
  baseQuery: fetchBaseQuery({
    baseUrl: import.meta.env.VITE_API_URL ?? 'http://localhost:8000',
    prepareHeaders: (headers, { getState }) => {
      const token = (getState() as RootState).auth.accessToken;
      if (token) headers.set('Authorization', `Bearer ${token}`);
      return headers;
    },
  }),
  tagTypes: ['Incident', 'Camera', 'User', 'Notification', 'Evidence', 'Trail'],
  endpoints: () => ({}),
});
