import { baseApi } from "@/store/baseApi";
import type { Incident, IncidentDetail, IncidentEvent, PaginatedIncidents, TransitionRequest } from "@/types";
import type { components, operations } from "@/types/api";

export type CameraOpenCount = components["schemas"]["CameraOpenCount"];
export type TrailCandidate = components["schemas"]["CandidateOut"];
export type TrailStop = components["schemas"]["TrailStopOut"];
export type Trail = components["schemas"]["TrailOut"];
export type LookoutState = components["schemas"]["LookoutState"];
export type SuggestedSubject = components["schemas"]["SuggestedSubjectOut"];

/**
 * `GET /incidents`'s query parameters, generated from the API (NFR-MAI-1)
 * rather than written out again here, so a filter added on the server (B13's
 * `notification_failed`, `unassignable` and `open`) is typed the moment the
 * snapshot is refreshed.
 */
export type IncidentQuery = NonNullable<
  operations["list_incidents_api_v1_incidents_get"]["parameters"]["query"]
>;

/**
 * M06/M07 incident endpoints.
 *
 * **Every state change goes through one route.** `POST /incidents/{id}/transitions`
 * is the whole of FR-M06-05, and the reason is that the state machine is
 * enforced in exactly one place. The seven verb endpoints this replaced
 * enforced it in seven, two of which disagreed (D25).
 */
export const incidentsApi = baseApi.injectEndpoints({
  endpoints: (builder) => ({
    incidents: builder.query<PaginatedIncidents, IncidentQuery | void>({
      query: (params) => ({ url: "/incidents", params: params ?? undefined }),
      // Tagged per row as well as as a list, so a single transition invalidates
      // that incident without refetching the whole queue behind it.
      providesTags: (result) =>
        result
          ? [
              ...result.items.map((i) => ({ type: "Incident" as const, id: i.incident_id })),
              { type: "Incident" as const, id: "LIST" },
            ]
          : [{ type: "Incident" as const, id: "LIST" }],
    }),

    incident: builder.query<IncidentDetail, string>({
      query: (id) => `/incidents/${id}`,
      providesTags: (_r, _e, id) => [{ type: "Incident", id }],
    }),

    /** Open incidents per camera and status, over the whole set: the command map's pins (FR-M08-01). */
    openByCamera: builder.query<CameraOpenCount[], void>({
      query: () => "/incidents/by-camera",
      providesTags: [{ type: "Incident" as const, id: "LIST" }],
    }),

    /** Who was in frame around an incident: FR-M04-04a's explicit choice of subject. */
    trailCandidates: builder.query<TrailCandidate[], string>({
      query: (id) => `/incidents/${id}/trail/candidates`,
    }),

    /**
     * The people the system proposes to follow, best first: those in contact with
     * others when the alert was raised. The console follows the first at once, so
     * nobody has to click a crop before the trail starts.
     */
    trailSuggested: builder.query<SuggestedSubject[], string>({
      query: (id) => `/incidents/${id}/trail/suggested`,
    }),

    /** The chosen person's movements across the estate (FR-M04-04, -06). */
    trail: builder.query<Trail, { incidentId: string; subject: string }>({
      query: ({ incidentId, subject }) => ({
        url: `/incidents/${incidentId}/trail`,
        params: { subject_sighting_id: subject },
      }),
    }),

    /** Whether the chosen people are shared with every guard on duty, and which. */
    lookout: builder.query<LookoutState, string>({
      query: (id) => `/incidents/${id}/lookout`,
      providesTags: (_r, _e, id) => [{ type: "Incident", id: `lookout:${id}` }],
    }),

    /** Share these people with every guard on duty: their picture (face blurred) and where they were last seen. */
    shareLookout: builder.mutation<LookoutState, { id: string; subjects: string[] }>({
      query: ({ id, subjects }) => ({
        url: `/incidents/${id}/lookout`,
        method: "PUT",
        body: { subject_sighting_ids: subjects },
      }),
      invalidatesTags: (_r, _e, { id }) => [{ type: "Incident", id: `lookout:${id}` }],
    }),

    stopLookout: builder.mutation<LookoutState, string>({
      query: (id) => ({ url: `/incidents/${id}/lookout`, method: "DELETE" }),
      invalidatesTags: (_r, _e, id) => [{ type: "Incident", id: `lookout:${id}` }],
    }),

    incidentEvents: builder.query<IncidentEvent[], string>({
      query: (id) => `/incidents/${id}/events`,
      providesTags: (_r, _e, id) => [{ type: "IncidentEvents", id }],
    }),

    /**
     * Move an incident through the lifecycle.
     *
     * **`client_action_id` is the caller's job** (FR-M06-06). One id per
     * logical action, reused across retries: a replay returns the original
     * result instead of a 409, so a lost response cannot apply a transition
     * twice. The operator client is not offline-first the way the guard app is,
     * but a flaky control-room link produces exactly the same double-submit.
     */
    transition: builder.mutation<Incident, { id: string; body: TransitionRequest }>({
      query: ({ id, body }) => ({
        url: `/incidents/${id}/transitions`,
        method: "POST",
        body,
      }),
      invalidatesTags: (_r, _e, { id }) => [
        { type: "Incident", id },
        { type: "Incident", id: "LIST" },
        { type: "IncidentEvents", id },
      ],
    }),
  }),
});

export const {
  useIncidentsQuery,
  useLazyIncidentsQuery,
  useIncidentQuery,
  useIncidentEventsQuery,
  useOpenByCameraQuery,
  useTrailCandidatesQuery,
  useTrailSuggestedQuery,
  useTrailQuery,
  useLookoutQuery,
  useShareLookoutMutation,
  useStopLookoutMutation,
  useTransitionMutation,
} = incidentsApi;
