import { baseApi } from "@/store/baseApi";
import type { components } from "@/types/api";

type S = components["schemas"];
export type Answer = S["AnswerOut"];
export type Narration = S["NarrationOut"];
export type Briefing = S["BriefingOut"];
export type Usage = S["UsageOut"];
export type Report = S["ReportOut"];

/**
 * The assistant (M12; F5): questions answered from fixed, read-only templates,
 * an incident's narration, the shift briefing, and how much of the hour's 30
 * questions this reader has used (FR-M12-08). Answers come in the reader's
 * language (B15). Narration and questions count against the limit, so they
 * are asked for, never fetched on their own.
 */
export const assistantApi = baseApi.injectEndpoints({
  endpoints: (builder) => ({
    capabilities: builder.query<{ capabilities: Record<string, unknown>[] }, void>({
      query: () => "/assistant/capabilities",
    }),
    usage: builder.query<Usage, void>({
      query: () => "/assistant/usage",
      providesTags: [{ type: "Assistant" as const, id: "USAGE" }],
    }),
    ask: builder.mutation<Answer, string>({
      query: (question) => ({ url: "/assistant/ask", method: "POST", body: { question } }),
      invalidatesTags: [{ type: "Assistant" as const, id: "USAGE" }],
    }),
    narrate: builder.mutation<Narration, string>({
      query: (incidentId) => ({ url: `/assistant/narrate/${incidentId}` }),
      invalidatesTags: [{ type: "Assistant" as const, id: "USAGE" }],
    }),
    briefing: builder.query<Briefing, void>({
      query: () => "/assistant/briefing",
    }),

    /** Reports: chosen from a list, so they always answer; they do not count against the hour's questions. */
    dayReport: builder.query<Report, string>({
      query: (day) => ({ url: "/assistant/reports/day", params: { day } }),
    }),
    cameraReport: builder.query<Report, { camera_id: string; start: string; end: string }>({
      query: (params) => ({ url: "/assistant/reports/camera", params }),
    }),
    incidentReport: builder.query<Report, string>({
      query: (incidentId) => `/assistant/reports/incident/${incidentId}`,
    }),
  }),
});

export const {
  useCapabilitiesQuery,
  useUsageQuery,
  useAskMutation,
  useNarrateMutation,
  useBriefingQuery,
  useLazyDayReportQuery,
  useLazyCameraReportQuery,
  useLazyIncidentReportQuery,
} = assistantApi;
