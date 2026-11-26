import type { IncidentQuery } from "@/domains/incidents/api";
import type { IncidentEventPayload } from "@/realtime/socket";
import type { DismissalReason, Incident } from "@/types";

/**
 * The operator's queue (F3, scene 1; FR-M07-02): two lists, each in priority
 * order over the whole set (`order=priority` on the server, so a CRITICAL from
 * an hour ago is not lost behind a page of newer MEDIUMs).
 */

/** Waiting for the operator's decision. */
/** What reaches an operator; LOW is logged only (D66). */
export const SHOWN_PRIORITIES: NonNullable<IncidentQuery["priority"]> = ["CRITICAL", "HIGH", "MEDIUM"];

export const NEEDS_DECISION: IncidentQuery = {
  status: ["PENDING_VERIFICATION"],
  // LOW is logged, never shown (D66): a queue of 1,800 of them buried the alerts.
  priority: SHOWN_PRIORITIES,
  order: "priority",
  page_size: 50,
};

/** Decided and not yet closed: verified, dispatched, acknowledged, on scene. */
export const IN_PROGRESS: IncidentQuery = {
  status: ["VERIFIED", "DISPATCHED", "ACKNOWLEDGED", "ON_SCENE"],
  order: "priority",
  page_size: 50,
};

const RANK: Record<Incident["priority"], number> = { CRITICAL: 0, HIGH: 1, MEDIUM: 2, LOW: 3 };

/** Queue order, as the server sorts it: priority, then newest first. */
export function byQueueOrder(a: Incident, b: Incident): number {
  return RANK[a.priority] - RANK[b.priority] || b.detection_time.localeCompare(a.detection_time);
}

/**
 * A queue row built from the `incident:created` event itself (F1, carried):
 * the event holds everything a row shows, so the row appears the moment the
 * event does, and the refetch that follows only fills in the rest. Until F3
 * each event refetched four lists before anything moved, measured at 1.4 s
 * after the event on a loaded machine against FR-M07-02's one second.
 */
export function incidentFromEvent(e: IncidentEventPayload): Incident {
  return {
    incident_id: e.incident_id,
    camera_id: e.camera_id,
    zone_id: e.zone_id,
    crime_class: e.crime_class as Incident["crime_class"],
    source: e.source as Incident["source"],
    priority: e.priority as Incident["priority"],
    status: e.status as Incident["status"],
    confidence: e.confidence,
    weapon_signal: e.weapon_signal,
    auto_verified: e.auto_verified,
    detection_time: e.detection_time,
    correlation_id: e.correlation_id ?? null,
  } as Incident;
}

/** FR-M07-06: the five reasons a dismissal may give, in the order keys 1 to 5 pick them. */
export const REASONS: { value: DismissalReason; label: string }[] = [
  { value: "FRIENDS_PLAYFUL", label: "Friends or play, not a fight" },
  { value: "CAMERA_ARTEFACT", label: "Camera artefact (glare, rain, insects)" },
  { value: "ANIMAL_VEHICLE", label: "An animal or a vehicle" },
  { value: "LOW_VIDEO_QUALITY", label: "Too poor to tell" },
  { value: "OTHER", label: "Something else" },
];
