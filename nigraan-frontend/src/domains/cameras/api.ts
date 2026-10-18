import { baseApi } from "@/store/baseApi";
import type { Camera, CameraCreate, CameraUpdate, ConnectionResult } from "@/types";

const LIST = [{ type: "Camera" as const, id: "LIST" }];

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

    /**
     * The camera's most recent frame, for the zone editor (FR-M07-09).
     *
     * **Fetched, not linked.** `<img src="/cameras/{id}/snapshot">` cannot
     * work: the browser will not attach an `Authorization` header to an image
     * request, so the route answers 401 and the operator gets a broken image
     * with no explanation. Going through RTK Query means the bearer token is
     * attached and a 401 still triggers the shared refresh-and-retry.
     *
     * **A data URL, not an object URL.** `URL.createObjectURL` needs a
     * matching `revokeObjectURL`, and RTK Query has no hook for "the cached
     * value changed" — `onCacheEntryAdded` resolves once, so the "New frame"
     * button would mint a fresh blob on every refetch, leak each previous one,
     * and eventually revoke the wrong URL. A snapshot is a ~8 KB JPEG, so
     * base64 costs ~11 KB in the store and there is no resource to leak.
     */
    cameraSnapshot: builder.query<string, string>({
      query: (id) => ({
        url: `/cameras/${id}/snapshot`,
        responseHandler: (response) =>
          response.blob().then(
            (blob) =>
              new Promise<string>((resolve, reject) => {
                const reader = new FileReader();
                reader.onerror = () => reject(reader.error);
                reader.onload = () => resolve(reader.result as string);
                reader.readAsDataURL(blob);
              }),
          ),
      }),
      providesTags: (_r, _e, id) => [{ type: "Camera", id: `snapshot-${id}` }],
      // The pipeline republishes on its heartbeat and the key lives 60 s, so
      // there is nothing newer to fetch inside that window.
      keepUnusedDataFor: 30,
    }),

    // ── The administrator's (B3, FR-M13-03). Addresses are write-only. ──────

    createCamera: builder.mutation<Camera, CameraCreate>({
      query: (body) => ({ url: "/cameras", method: "POST", body }),
      invalidatesTags: LIST,
    }),
    updateCamera: builder.mutation<Camera, { id: string; changes: CameraUpdate }>({
      query: ({ id, changes }) => ({ url: `/cameras/${id}`, method: "PATCH", body: changes }),
      invalidatesTags: (_r, _e, { id }) => [...LIST, { type: "Camera", id }],
    }),
    retireCamera: builder.mutation<Camera, string>({
      query: (id) => ({ url: `/cameras/${id}`, method: "DELETE" }),
      invalidatesTags: (_r, _e, id) => [...LIST, { type: "Camera", id }],
    }),
    /** Test Connection: an address not yet saved, or a saved camera's own. */
    testConnection: builder.mutation<ConnectionResult, { rtsp_url: string } | { camera_id: string }>({
      query: (target) =>
        "camera_id" in target
          ? { url: `/cameras/${target.camera_id}/test-connection`, method: "POST" }
          : { url: "/cameras/test-connection", method: "POST", body: target },
    }),
  }),
});

export const {
  useCamerasQuery,
  useCameraQuery,
  useCameraSnapshotQuery,
  useCreateCameraMutation,
  useRetireCameraMutation,
  useTestConnectionMutation,
  useUpdateCameraMutation,
} = camerasApi;
