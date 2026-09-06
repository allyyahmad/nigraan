import { baseApi } from "../baseApi";
import type { Camera } from "../../types";

/**
 * M02/M13 camera endpoints.
 *
 * The status vocabulary is `HEALTHY | DEGRADED | OFFLINE` — **not**
 * `online | offline | degraded`. The old fixture layer used the latter, which
 * disagreed with the backend in both spelling and meaning: `degraded` was a
 * frame-rate observation there and is a health state here.
 */
export const camerasApi = baseApi.injectEndpoints({
  endpoints: (builder) => ({
    cameras: builder.query<Camera[], { include_inactive?: boolean } | void>({
      query: (params) => ({ url: "/cameras", params: params ?? undefined }),
      providesTags: (result) =>
        result
          ? [
              ...result.map((c) => ({ type: "Camera" as const, id: c.camera_id })),
              { type: "Camera" as const, id: "LIST" },
            ]
          : [{ type: "Camera" as const, id: "LIST" }],
    }),

    camera: builder.query<Camera, string>({
      query: (id) => `/cameras/${id}`,
      providesTags: (_r, _e, id) => [{ type: "Camera", id }],
    }),
  }),
});

export const { useCamerasQuery, useCameraQuery } = camerasApi;
