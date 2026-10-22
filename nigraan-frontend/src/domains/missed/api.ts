import { baseApi } from "@/store/baseApi";
import type { components } from "@/types/api";

export type MissedDetection = components["schemas"]["MissedDetectionOut"];
export type MissedDetectionCreate = components["schemas"]["MissedDetectionCreate"];
export type MissedDetectionPage = components["schemas"]["MissedDetectionPage"];

/** Reporting what the AI missed (FR-M07-08), a training example for M10. */
export const missedApi = baseApi.injectEndpoints({
  endpoints: (builder) => ({
    /** The reports, newest first, for the review of the AI (F6). */
    missedReports: builder.query<MissedDetectionPage, { limit: number }>({
      query: (params) => ({ url: "/missed-detections", params }),
    }),
    reportMissed: builder.mutation<MissedDetection, MissedDetectionCreate>({
      query: (body) => ({ url: "/missed-detections", method: "POST", body }),
    }),
  }),
});

export const { useReportMissedMutation, useMissedReportsQuery } = missedApi;
