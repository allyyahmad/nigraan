import { baseApi } from "@/store/baseApi";
import type { GatekeeperFunnel } from "@/types";
import type { components } from "@/types/api";

type S = components["schemas"];
export type Heatmap = S["Heatmap"];
export type Trends = S["Trends"];
export type Patrol = S["Patrol"];
export type ModelReview = S["ModelReview"];
export type Summary = S["Summary"];
export type ExportStatus = S["ExportStatusOut"];

/**
 * M10 analytics — FR-M10-03.
 *
 * **This replaces a hardcoded array.** `GatekeeperFunnel.tsx` shipped with six
 * literal stages and invented percentages (38.4 %, 11.6 %, 5.7 %, 0.82 %,
 * 0.11 %), rendered on the operator dashboard behind a green `PASS` badge and a
 * "99.89 % reduction" figure computed from those constants. Nothing measured
 * any of it — the same fabrication as the "99.98 % uptime" removed at 2.5.
 *
 * It also disagreed with the requirements it cited: it listed `ingest` as a
 * stage where the real first stage is frame skip, described Bouncer 3 as
 * "sustained motion >= 0.4 s" when it scores speed against direction
 * incoherence, and labelled Tier-1 "per-frame crime probs" where FR-M03-04 says
 * Tier-1 is binary and **shall not assign a crime class**.
 *
 * The endpoint returns only the stages that have data, so a stage the pipeline
 * has not reached is absent rather than zero — a zeroed stage is
 * indistinguishable from a broken one.
 */
export const analyticsApi = baseApi.injectEndpoints({
  endpoints: (builder) => ({
    gatekeeperFunnel: builder.query<
      GatekeeperFunnel,
      { hours?: number; camera_id?: string; shadow_mode?: boolean } | void
    >({
      query: (params) => ({ url: "/analytics/gatekeeper-funnel", params: params ?? undefined }),
      providesTags: [{ type: "Funnel", id: "LIST" }],
      // The pipeline flushes counters in five-minute buckets, so polling
      // faster than that returns the same numbers. Sixty seconds keeps the
      // panel current within a bucket without asking for what cannot change.
      keepUnusedDataFor: 60,
    }),

    /** B6: verified incidents per camera position, for the heatmap (FR-M09-01, FR-M08-07). */
    heatmap: builder.query<Heatmap, { days: number; crime_class?: string }>({
      query: (params) => ({ url: "/analytics/heatmap", params }),
    }),
    /** The headline figures against the window before, response times by week, and classes. */
    summary: builder.query<Summary, { days: number }>({
      query: (params) => ({ url: "/analytics/summary", params }),
    }),
    /** B6: by hour, weekday and month, with peaks (FR-M09-02). */
    trends: builder.query<Trends, { days: number }>({
      query: (params) => ({ url: "/analytics/trends", params }),
    }),
    /** B6: busiest windows and places, counts and recency only (FR-M09-03). */
    patrol: builder.query<Patrol, { days: number }>({
      query: (params) => ({ url: "/analytics/patrol", params }),
    }),
    /** B9: what the estate records about the AI (FR-M10-05, -06, -11, -12). */
    modelReview: builder.query<ModelReview, { days: number }>({
      query: (params) => ({ url: "/analytics/model-review", params }),
    }),
    /** FR-M10-09: the active-learning exports on disk (administrators). */
    exports: builder.query<ExportStatus, void>({
      query: () => "/admin/exports",
    }),
  }),
});

export const {
  useGatekeeperFunnelQuery,
  useHeatmapQuery,
  useSummaryQuery,
  useTrendsQuery,
  usePatrolQuery,
  useModelReviewQuery,
  useExportsQuery,
} = analyticsApi;
