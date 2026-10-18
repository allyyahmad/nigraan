import { baseApi } from "@/store/baseApi";
import type { SystemStatus } from "@/types";
import type { components } from "@/types/api";

export type CoverageAnswer = components["schemas"]["CoverageAnswer"];

/**
 * System-wide state for the app shell (B12): whether the internet link is up.
 *
 * Read once when the shell mounts, then refetched whenever the realtime service
 * hears `system:uplink`, so the partition banner follows the server's probe
 * without polling. During a partition the edge server is still reachable on
 * the LAN; it is the internet beyond it that is not.
 */
export const systemApi = baseApi.injectEndpoints({
  endpoints: (builder) => ({
    systemStatus: builder.query<SystemStatus, void>({
      query: () => "/system/status",
      providesTags: ["System"],
    }),

    /** Were we blind, and where (FR-M02-04b): coverage gaps overlapping a window. */
    coverageGaps: builder.query<CoverageAnswer, { since: string; camera_id?: string }>({
      query: (params) => ({ url: "/coverage/gaps", params }),
      providesTags: ["System"],
    }),
  }),
});

export const { useSystemStatusQuery, useCoverageGapsQuery } = systemApi;
