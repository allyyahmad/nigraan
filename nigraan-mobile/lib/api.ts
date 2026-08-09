/**
 * RTK Query API slice for nigraan-mobile.
 *
 * baseUrl points to a mock server for the 30% milestone.
 * Swap to real backend: change BASE_URL in one place.
 *
 * The mocked baseQuery intercepts all calls and returns fixture data from
 * lib/mocks.ts so the app is fully functional offline during development.
 */

import { createApi, BaseQueryFn } from '@reduxjs/toolkit/query/react';
import type {
  LoginRequest,
  LoginResponse,
  Incident,
  IncidentStatus,
  PanicAlert,
  IncidentTransition,
  DutyStatusUpdate,
  IncidentEvent,
} from '../types';
import {
  MOCK_LOGIN_RESPONSE,
  MOCK_INCIDENTS,
  MOCK_INCIDENT_EVENTS,
  MOCK_PANIC_ALERT,
  MOCK_CREDENTIALS,
} from './mocks';

// ---------------------------------------------------------------------------
// Simulated network delay (ms) — makes UI transitions realistic in dev
// ---------------------------------------------------------------------------
const FAKE_LATENCY = 400;

const GUARD_TRANSITIONS: Partial<Record<IncidentStatus, IncidentStatus>> = {
  DISPATCHED: 'ACKNOWLEDGED',
  ACKNOWLEDGED: 'ON_SCENE',
  ON_SCENE: 'RESOLVED',
};

/**
 * Client action ids already applied, so a replayed transition is a no-op
 * (FR-M06-06). In-memory here because the mock server is in-memory; the real
 * M06 persists these on `incident_events.client_action_id` with a unique index.
 */
const SEEN_ACTION_IDS = new Set<string>();

function delay(ms: number) {
  return new Promise<void>((res) => setTimeout(res, ms));
}

// ---------------------------------------------------------------------------
// Mock base query — replace with fetchBaseQuery({ baseUrl: BASE_URL }) once
// the FastAPI backend is reachable.
// ---------------------------------------------------------------------------
// eslint-disable-next-line @typescript-eslint/no-explicit-any
const mockBaseQuery: BaseQueryFn<any, unknown, unknown> = async (args) => {
  await delay(FAKE_LATENCY);

  const {
    url,
    method = 'GET',
    body,
  } = args as {
    url: string;
    method?: string;
    body?: unknown;
  };

  // ── Auth ──────────────────────────────────────────────────────────────────
  if (url === '/auth/login' && method === 'POST') {
    const req = body as LoginRequest;
    const email = req.email.trim().toLowerCase();
    const accepted =
      (email === MOCK_CREDENTIALS.email && req.password === MOCK_CREDENTIALS.password) ||
      (email === 'guard@nigraan.local' && req.password === 'demo') ||
      (email === 'guard@nigraan.io' && req.password === 'demo');

    if (accepted) {
      return { data: MOCK_LOGIN_RESPONSE as LoginResponse };
    }
    return {
      error: { status: 401, data: { detail: 'Invalid credentials.' } },
    };
  }

  if (url === '/auth/logout' && method === 'POST') {
    return { data: { ok: true } };
  }

  // ── Incidents ─────────────────────────────────────────────────────────────
  if (url === '/incidents/my' && method === 'GET') {
    return { data: MOCK_INCIDENTS };
  }

  const incidentDetailMatch = url.match(/^\/incidents\/([^/]+)$/);
  if (incidentDetailMatch && method === 'GET') {
    const id = incidentDetailMatch[1];
    const found = MOCK_INCIDENTS.find((i) => i.incident_id === id);
    if (found) return { data: found };
    return { error: { status: 404, data: { detail: 'Incident not found.' } } };
  }

  const incidentEventsMatch = url.match(/^\/incidents\/([^/]+)\/events$/);
  if (incidentEventsMatch && method === 'GET') {
    const id = incidentEventsMatch[1];
    const events = MOCK_INCIDENT_EVENTS.filter((e) => e.incident_id === id);
    return { data: events };
  }

  if (url === '/incidents/transition' && method === 'POST') {
    const req = body as IncidentTransition;
    const incident = MOCK_INCIDENTS.find((i) => i.incident_id === req.incident_id);
    if (!incident) {
      return {
        error: { status: 404, data: { detail: 'Incident not found.' } },
      };
    }

    // Idempotent replay (FR-M06-06). A transition that reached the server but
    // whose response was lost gets resent by the offline queue carrying the
    // same client_action_id. Return the current incident instead of a 409 —
    // otherwise the guard sees a spurious conflict for an action that worked.
    if (SEEN_ACTION_IDS.has(req.client_action_id)) {
      return { data: { ...incident } as Incident };
    }

    const expected = GUARD_TRANSITIONS[incident.status];
    if (expected !== req.new_status) {
      return {
        error: {
          status: 409,
          data: {
            detail: `Invalid transition ${incident.status} -> ${req.new_status}`,
          },
        },
      };
    }

    const prevStatus = incident.status;
    incident.status = req.new_status;
    SEEN_ACTION_IDS.add(req.client_action_id);
    MOCK_INCIDENT_EVENTS.push({
      event_id: `evt-${Date.now()}`,
      incident_id: incident.incident_id,
      event_type: 'STATUS_CHANGE',
      actor_id: req.actor_id,
      actor_role: 'FIELD_GUARD',
      ts: new Date().toISOString(),
      prev_status: prevStatus,
      new_status: req.new_status,
      client_action_id: req.client_action_id,
      notes: req.notes,
    });

    return {
      data: { ...incident } as Incident,
    };
  }

  // ── Guard duty status ──────────────────────────────────────────────────────
  if (url === '/guards/duty-status' && method === 'POST') {
    const req = body as DutyStatusUpdate;
    return { data: { ...req, accepted: true } };
  }

  // ── Panic alert ────────────────────────────────────────────────────────────
  if (url === '/guards/panic' && method === 'POST') {
    return {
      data: {
        ...MOCK_PANIC_ALERT,
        ...(body as Partial<PanicAlert>),
        panic_id: `panic-${Date.now()}`,
        ts: new Date().toISOString(),
      } as PanicAlert,
    };
  }

  return {
    error: {
      status: 404,
      data: { detail: `Mock: no handler for ${method} ${url}` },
    },
  };
};

// ---------------------------------------------------------------------------
// API slice
// ---------------------------------------------------------------------------
export const nigraanApi = createApi({
  reducerPath: 'nigraanApi',
  baseQuery: mockBaseQuery,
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
      query: () => ({ url: '/incidents/my', method: 'GET' }),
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

    getIncidentEvents: builder.query<IncidentEvent[], string>({
      query: (id) => ({ url: `/incidents/${id}/events`, method: 'GET' }),
    }),

    transitionIncident: builder.mutation<Incident, IncidentTransition>({
      query: (body) => ({
        url: '/incidents/transition',
        method: 'POST',
        body,
      }),
      invalidatesTags: (_result, _err, arg) => [
        { type: 'Incident', id: arg.incident_id },
        { type: 'Incident', id: 'LIST' },
      ],
    }),

    // ── Guard ─────────────────────────────────────────────────────────────
    updateDutyStatus: builder.mutation<DutyStatusUpdate & { accepted: boolean }, DutyStatusUpdate>({
      query: (body) => ({
        url: '/guards/duty-status',
        method: 'POST',
        body,
      }),
      invalidatesTags: [{ type: 'Guard', id: 'STATUS' }],
    }),

    sendPanicAlert: builder.mutation<PanicAlert, Partial<PanicAlert>>({
      query: (body) => ({ url: '/guards/panic', method: 'POST', body }),
    }),
  }),
});

export const {
  useLoginMutation,
  useLogoutMutation,
  useGetMyIncidentsQuery,
  useGetIncidentQuery,
  useGetIncidentEventsQuery,
  useTransitionIncidentMutation,
  useUpdateDutyStatusMutation,
  useSendPanicAlertMutation,
} = nigraanApi;
