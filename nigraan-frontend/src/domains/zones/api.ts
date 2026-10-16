import { baseApi } from "@/store/baseApi";
import type { Zone, ZoneCreate, ZoneUpdate } from "@/types";

/**
 * Zone CRUD — FR-M07-09, FR-M13-04.
 *
 * **Every mutation here changes what a running pipeline does.** The backend
 * publishes on `config:pipeline` after each write and M03 reloads inside five
 * seconds without a restart, which is the difference between a zone editor and
 * a zone editor that works. Nothing on the client needs to do anything to make
 * that happen — but it does mean a careless save arms a real rule on a real
 * camera, which is why the editor requires a camera before it will save.
 *
 * **Deletes are soft.** The API sets `is_active = false` and returns the row,
 * because incidents already raised carry a `zone_id` and stripping it would
 * leave them pointing at nothing. So a deleted zone is still listed unless the
 * caller filters it out — the list query below asks for active zones only, and
 * the editor's "deleted" state is `is_active: false`, not absence.
 */
export const zonesApi = baseApi.injectEndpoints({
  endpoints: (builder) => ({
    zones: builder.query<Zone[], { include_inactive?: boolean } | void>({
      query: (params) => ({ url: "/zones", params: params ?? undefined }),
      providesTags: (result) =>
        result
          ? [
              ...result.map((z) => ({ type: "Zone" as const, id: z.zone_id })),
              { type: "Zone" as const, id: "LIST" },
            ]
          : [{ type: "Zone" as const, id: "LIST" }],
    }),

    zone: builder.query<Zone, string>({
      query: (id) => `/zones/${id}`,
      providesTags: (_r, _e, id) => [{ type: "Zone", id }],
    }),

    createZone: builder.mutation<Zone, ZoneCreate>({
      query: (body) => ({ url: "/zones", method: "POST", body }),
      invalidatesTags: [{ type: "Zone", id: "LIST" }],
    }),

    updateZone: builder.mutation<Zone, { zone_id: string; patch: ZoneUpdate }>({
      // PATCH, and the body carries only what changed: the API applies
      // `exclude_unset`, so sending a whole zone back would blank any field the
      // editor had not loaded.
      query: ({ zone_id, patch }) => ({ url: `/zones/${zone_id}`, method: "PATCH", body: patch }),
      invalidatesTags: (_r, _e, { zone_id }) => [
        { type: "Zone", id: zone_id },
        { type: "Zone", id: "LIST" },
      ],
    }),

    deleteZone: builder.mutation<Zone, string>({
      query: (id) => ({ url: `/zones/${id}`, method: "DELETE" }),
      invalidatesTags: (_r, _e, id) => [
        { type: "Zone", id },
        { type: "Zone", id: "LIST" },
      ],
    }),
  }),
});

export const {
  useZonesQuery,
  useZoneQuery,
  useCreateZoneMutation,
  useUpdateZoneMutation,
  useDeleteZoneMutation,
} = zonesApi;
