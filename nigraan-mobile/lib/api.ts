/**
 * What the guard app asks the edge server (F3, scene 5).
 *
 * The base address is resolved at call time (`serverUrl.ts`, BDR-009: the
 * server is a box on the estate's LAN, reachable when the internet is not).
 * The bearer token comes from the secure store; a 401 renews it once and
 * retries, and a refused renewal ends the session (`session.ts`).
 */

import { createApi, fetchBaseQuery, type BaseQueryFn, type FetchArgs } from '@reduxjs/toolkit/query/react';
import type { FetchBaseQueryError } from '@reduxjs/toolkit/query';

import { accessToken, renew } from './session';
import { getServerUrl } from './serverUrl';
import type { Assignment, DutyState, DutyStatus, PanicAlert, PanicRequest, Transition } from '../types';

const baseQuery: BaseQueryFn<string | FetchArgs, unknown, FetchBaseQueryError> = async (args, api, extra) => {
  const baseUrl = await getServerUrl();
  const send = async (token: string | null) =>
    fetchBaseQuery({
      baseUrl,
      prepareHeaders: (headers) => {
        if (token) headers.set('authorization', `Bearer ${token}`);
        return headers;
      },
    })(args, api, extra);

  let result = await send(await accessToken());
  if (result.error?.status === 401) {
    let fresh: string | null = null;
    try {
      fresh = await renew();
    } catch {
      // Unreachable: report the original refusal; the session may yet be alive.
      return result;
    }
    if (fresh) result = await send(fresh);
  }
  return result;
};

export type LookoutPlace = {
  camera_name: string;
  area: string | null;
  last_seen: string;
  confirmed: boolean;
  snapshot_url: string | null;
};
export type Lookout = {
  incident_id: string;
  crime_class: string;
  camera_name: string;
  area: string | null;
  detection_time: string;
  shared_at: string;
  people: {
    subject_sighting_id: string;
    snapshot_url: string | null;
    last_seen: LookoutPlace | null;
    places: LookoutPlace[];
  }[];
};

export const nigraanApi = createApi({
  reducerPath: 'nigraanApi',
  baseQuery,
  tagTypes: ['Assignment', 'Duty', 'System', 'Lookout'],
  endpoints: (builder) => ({
    assignments: builder.query<Assignment[], { activeOnly: boolean; limit?: number }>({
      query: ({ activeOnly, limit }) => ({
        url: '/guards/me/incidents',
        params: { active_only: activeOnly, ...(limit ? { limit } : {}) },
      }),
      providesTags: (result) => [
        ...(result ?? []).map((a) => ({ type: 'Assignment' as const, id: a.incident_id })),
        { type: 'Assignment' as const, id: 'LIST' },
      ],
    }),

    /** The estate's internet link (B12), refreshed on the socket's `system:uplink`. */
    systemStatus: builder.query<
      { uplink: { state: 'up' | 'down' | 'unknown'; since?: string | null } },
      void
    >({
      query: () => '/system/status',
      providesTags: ['System'],
    }),

    /** People the control room shared with every guard on duty: picture (face blurred), last seen. */
    lookouts: builder.query<Lookout[], void>({
      query: () => '/guards/me/lookouts',
      providesTags: ['Lookout'],
    }),

    duty: builder.query<DutyState, void>({
      query: () => '/guards/me/duty',
      providesTags: [{ type: 'Duty', id: 'ME' }],
    }),

    setDuty: builder.mutation<DutyState, { status: DutyStatus; lat?: number; lng?: number }>({
      query: (body) => ({ url: '/guards/me/duty', method: 'POST', body }),
      invalidatesTags: [{ type: 'Duty', id: 'ME' }],
    }),

    reportPosition: builder.mutation<DutyState, { lat: number; lng: number }>({
      query: (body) => ({ url: '/guards/me/location', method: 'POST', body }),
    }),

    transition: builder.mutation<unknown, Transition>({
      query: ({ incident_id, ...body }) => ({
        url: `/incidents/${incident_id}/transitions`,
        method: 'POST',
        body,
      }),
      invalidatesTags: (_r, _e, { incident_id }) => [
        { type: 'Assignment', id: incident_id },
        { type: 'Assignment', id: 'LIST' },
        { type: 'Duty', id: 'ME' },
      ],
    }),

    panic: builder.mutation<PanicAlert, PanicRequest>({
      query: (body) => ({ url: '/guards/me/panic', method: 'POST', body }),
    }),

    pushToken: builder.mutation<void, { token: string | null }>({
      query: (body) => ({ url: '/guards/me/push-token', method: 'PUT', body }),
    }),
  }),
});

export const {
  useSystemStatusQuery,
  useAssignmentsQuery,
  useDutyQuery,
  useLookoutsQuery,
  useSetDutyMutation,
  useReportPositionMutation,
  useTransitionMutation,
  usePanicMutation,
  usePushTokenMutation,
} = nigraanApi;
