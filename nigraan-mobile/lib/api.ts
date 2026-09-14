/**
 * RTK Query API slice for nigraan-mobile — task 4.9.
 *
 * **This talked to a mock for three phases, and every route it named was
 * wrong.** `/incidents/my`, `/incidents/transition` and `/guards/panic` did not
 * exist on the server and never had; the mock answered all three, so the app
 * looked finished and would have failed on first contact with the real API.
 * The routes are now the ones the backend actually serves, and the payloads are
 * the shapes it actually accepts:
 *
 * | was | is |
 * | --- | --- |
 * | `POST /incidents/transition` with `incident_id` in the body | `POST /incidents/{id}/transitions` |
 * | `new_status` | `to` |
 * | `notes` | `reason` |
 * | `actor_id` in the body | **nothing** — the server reads the token |
 * | `GET /incidents/my` | `GET /guards/me/incidents` |
 * | `POST /guards/duty-status` | `POST /guards/me/duty` |
 * | `POST /guards/panic` | `POST /guards/me/panic` |
 *
 * **`actor_id` is gone rather than renamed.** A client-supplied actor is a
 * client claiming to be somebody; the server takes it from the bearer token,
 * and sending one would at best be ignored and at worst be believed.
 *
 * **The base URL is resolved, not constant** — see `serverUrl.ts`. BDR-009
 * makes the LAN socket the primary dispatch channel precisely because it works
 * during an internet partition, and an app pinned to a public hostname would
 * lose the one path that survives the outage.
 */

import { createApi, fetchBaseQuery, type BaseQueryFn, type FetchArgs } from '@reduxjs/toolkit/query/react';
import type {
  LoginRequest,
  LoginResponse,
  Incident,
  PanicAlert,
  PanicRequest,
  IncidentTransition,
  DutyStatusUpdate,
} from '../types';
import { getToken } from './secureStore';
import { getServerUrl } from './serverUrl';

/**
 * A `fetchBaseQuery` whose base URL is discovered at call time.
 *
 * RTK Query wants `baseUrl` up front; this app cannot know it until the device
 * has read its configuration, so the real query is built per request and the
 * token is attached from secure storage rather than from Redux — a token in the
 * store is a token in any state snapshot that gets logged.
 */
const dynamicBaseQuery: BaseQueryFn<string | FetchArgs, unknown, unknown> = async (
  args,
  apiArg,
  extraOptions,
) => {
  const baseUrl = await getServerUrl();
  const raw = fetchBaseQuery({
    baseUrl,
    prepareHeaders: async (headers) => {
      const token = await getToken();
      if (token) headers.set('authorization', `Bearer ${token}`);
      return headers;
    },
  });
  return raw(args, apiArg, extraOptions);
};

export const nigraanApi = createApi({
  reducerPath: 'nigraanApi',
  baseQuery: dynamicBaseQuery,
  tagTypes: ['Incident', 'Guard'],
  endpoints: (builder) => ({
    // ── Auth ──────────────────────────────────────────────────────────────
    login: builder.mutation<LoginResponse, LoginRequest>({
      query: (body) => ({ url: '/auth/login', method: 'POST', body }),
    }),

    logout: builder.mutation<{ ok: boolean }, void>({
      query: () => ({ url: '/auth/logout', method: 'POST' }),
    }),

    // ── Incidents ─────────────────────────────────────────────────────────
    getMyIncidents: builder.query<Incident[], void>({
      // The guard's own assignments. A field guard gets 403 on `/incidents`,
      // which is correct — and is why this endpoint exists.
      query: () => ({ url: '/guards/me/incidents', method: 'GET' }),
      providesTags: (result) =>
        result
          ? [
              ...result.map(({ incident_id }) => ({
                type: 'Incident' as const,
                id: incident_id,
              })),
              { type: 'Incident', id: 'LIST' },
            ]
          : [{ type: 'Incident', id: 'LIST' }],
    }),

    getIncident: builder.query<Incident, string>({
      query: (id) => ({ url: `/incidents/${id}`, method: 'GET' }),
      providesTags: (_result, _err, id) => [{ type: 'Incident', id }],
    }),

    // `getIncidentEvents` was removed with the mock. No screen used it, and a
    // guard gets **403** on `/incidents/{id}/events` — the response log is a
    // control-room view. A hook that nothing calls and that would fail if
    // anything did is a trap for whoever wires it up next.

    transitionIncident: builder.mutation<Incident, IncidentTransition>({
      // The id goes in the path, and `actor_id` is not sent at all: the server
      // reads the actor from the bearer token, and a client-supplied one is a
      // client claiming to be somebody.
      query: ({ incident_id, new_status, notes, client_action_id }) => ({
        url: `/incidents/${incident_id}/transitions`,
        method: 'POST',
        body: { to: new_status, reason: notes, client_action_id },
      }),
      invalidatesTags: (_result, _err, arg) => [
        { type: 'Incident', id: arg.incident_id },
        { type: 'Incident', id: 'LIST' },
      ],
    }),

    // ── Guard ─────────────────────────────────────────────────────────────
    updateDutyStatus: builder.mutation<DutyStatusUpdate & { accepted: boolean }, DutyStatusUpdate>({
      // No `guard_id` — the server derives it from the token, so one guard
      // cannot put another on duty or take them off it mid-incident.
      query: ({ status, lat, lng }) => ({
        url: '/guards/me/duty',
        method: 'POST',
        body: { status, lat, lng },
      }),
      invalidatesTags: [{ type: 'Guard', id: 'STATUS' }],
    }),

    sendPanicAlert: builder.mutation<PanicAlert, PanicRequest>({
      query: (body) => ({ url: '/guards/me/panic', method: 'POST', body }),
    }),
  }),
});

export const {
  useLoginMutation,
  useLogoutMutation,
  useGetMyIncidentsQuery,
  useGetIncidentQuery,
  useTransitionIncidentMutation,
  useUpdateDutyStatusMutation,
  useSendPanicAlertMutation,
} = nigraanApi;
