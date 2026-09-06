import { LIFECYCLE_ORDER } from "@/types";
import type { IncidentEvent } from "@/types";
import type { IncidentState, TimelineEvent } from "./IncidentTimeline";

/**
 * Build the timeline from the **real** `incident_events` rows.
 *
 * This replaces `deriveEvents`, which synthesised a plausible log from an
 * incident's current status — inventing `VERIFIED at +22s by OP-204` and
 * `ACKNOWLEDGED at +41s by GUARD-09` for incidents nobody had touched. It was
 * convincing, and it appeared on the evidence panel next to real data.
 *
 * `incident_events` is append-only and authoritative, and it already carries
 * the actor: `actor_role` is `SYSTEM` with a null `actor_id` for the automatic
 * transitions, which is a distinction a synthesised log cannot make.
 */
export function toTimeline(events: readonly IncidentEvent[] | undefined): TimelineEvent[] {
  return (events ?? [])
    .filter((e) => LIFECYCLE_ORDER.includes(e.new_status as (typeof LIFECYCLE_ORDER)[number]))
    .map((e) => ({
      state: e.new_status as IncidentState,
      at: e.ts,
      by: e.actor_role === "SYSTEM" ? "system" : (e.actor_id?.slice(0, 8) ?? e.actor_role),
    }));
}
