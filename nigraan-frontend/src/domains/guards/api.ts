import { baseApi } from "@/store/baseApi";
import type { components } from "@/types/api";

type S = components["schemas"];
export type GuardOnDuty = S["GuardOnDuty"];
export type NearestGuardResponse = S["NearestGuardResponse"];
export type NearestGuard = S["NearestGuard"];

/**
 * Who is on shift and where — FR-M08-02, FR-M08-04, task 4.8.
 *
 * **The badges poll every 30 seconds because the requirement says so.**
 * FR-M08-02: "on-duty guard location badges updated every **30 seconds** from
 * M11 GPS pings." That is also the rate the guard app pings at, so anything
 * faster reads the same row twice and anything slower shows a dot that has
 * moved.
 *
 * **`position_fresh` is not decoration.** The backend refuses to call a stale
 * fix a location (see `app/incidents/duty.py`), and the map has to make the
 * same distinction visible: a badge drawn at a confident-looking position from
 * a forty-minute-old ping is how an operator sends somebody to the wrong gate.
 */
export const guardsApi = baseApi.injectEndpoints({
  endpoints: (builder) => ({
    guardsOnDuty: builder.query<GuardOnDuty[], void>({
      query: () => ({ url: "/guards/on-duty" }),
      providesTags: [{ type: "Guard" as const, id: "ON_DUTY" }],
    }),

    nearestGuard: builder.query<NearestGuardResponse, string>({
      query: (camera_id) => ({ url: "/guards/nearest", params: { camera_id } }),
      // Not cached against the guard list: the ranking depends on the camera as
      // well as on who is on shift, and a stale pre-selection is a dispatch to
      // the wrong person.
      providesTags: (_r, _e, camera_id) => [{ type: "Guard" as const, id: camera_id }],
    }),
  }),
});

export const { useGuardsOnDutyQuery, useNearestGuardQuery, useLazyNearestGuardQuery } = guardsApi;
