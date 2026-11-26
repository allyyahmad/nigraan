import { baseApi } from "@/store/baseApi";
import type { components } from "@/types/api";

type S = components["schemas"];
export type EvidenceOut = S["EvidenceOut"];
export type UnmaskOut = S["UnmaskOut"];
export type HoldOut = S["HoldOut"];

/** What an administrator does to keep, or stop keeping, an incident's footage. */
export type KeepingAction = "hold" | "hold/release" | "case/release";

/**
 * An incident's clip and stills — FR-M08-05's Evidence tab, FR-M05-04/05.
 *
 * **Every URL here is pre-signed and short-lived**, so the cache must not
 * outlive them. `EVIDENCE_URL_TTL` is an hour for the blurred copy and five
 * minutes for an unmasked original; a cached response older than that hands the
 * operator a link that 403s, which looks like missing evidence rather than an
 * expired signature.
 *
 * **The unmask is a mutation, not a query, and deliberately.** It writes an
 * `UNMASK_REQUESTED` audit row before the URL exists (FR-M05-05) — asking for
 * the unblurred original is an *action* somebody is accountable for, and RTK
 * Query would happily re-run a query on focus or reconnect. An audit trail with
 * duplicate entries nobody chose to create is a worse record than none.
 */
export const evidenceApi = baseApi.injectEndpoints({
  endpoints: (builder) => ({
    evidence: builder.query<EvidenceOut, string>({
      query: (incidentId) => ({ url: `/incidents/${incidentId}/evidence` }),
      providesTags: (_r, _e, id) => [{ type: "Evidence" as const, id }],
      // Shorter than the hour a blurred URL is signed for, so a tab reopened
      // later re-signs rather than replaying a dead link.
      keepUnusedDataFor: 300,
    }),

    unmaskEvidence: builder.mutation<UnmaskOut, { incidentId: string; reason: string }>({
      query: ({ incidentId, reason }) => ({
        url: `/incidents/${incidentId}/evidence/unmask`,
        method: "POST",
        body: { reason },
      }),
    }),

    // Audited actions, like the unmask: mutations, never re-run on their own.
    keepEvidence: builder.mutation<HoldOut, { incidentId: string; action: KeepingAction; reason: string }>({
      query: ({ incidentId, action, reason }) => ({
        url: `/incidents/${incidentId}/evidence/${action}`,
        method: "POST",
        body: { reason },
      }),
      invalidatesTags: (_r, _e, { incidentId }) => [{ type: "Evidence" as const, id: incidentId }],
    }),
  }),
});

export const { useEvidenceQuery, useUnmaskEvidenceMutation, useKeepEvidenceMutation } = evidenceApi;
