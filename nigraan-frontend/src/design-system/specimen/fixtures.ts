/**
 * Specimen data: the real `IncidentOut` shape and the seeded estate's camera
 * and zone names, at 03:14 on a weeknight, because that is the hour this design
 * is for. The names drop the em dashes the backend seed still uses ("Main gate
 * — entry"); the seed follows in FRONTEND_PLAN.md item B11.
 *
 * Each row exists to exercise something specific; the comment says what.
 */

import type { Incident } from "../incident-format";

/** 03:14:30 PKT (UTC+5). Elapsed times are measured from here. */
export const NOW = new Date("2026-10-15T22:14:30Z");

export const CAMERAS: Record<string, string> = {
  "cam-01": "Main gate entry",
  "cam-02": "Main gate exit",
  "cam-03": "North wall west",
  "cam-05": "Children's park",
  "cam-06": "Community hall",
  "cam-07": "Street 4 junction",
  "cam-08": "Rear service lane",
};

export const ZONES: Record<string, string> = {
  "zone-north": "North wall perimeter",
  "zone-park": "Children's park after hours",
};

function incident(over: Partial<Incident> & Pick<Incident, "incident_id">): Incident {
  return {
    crime_class: "Fighting",
    source: "MODEL",
    confidence: 0.8,
    weapon_signal: false,
    camera_id: "cam-01",
    zone_id: null,
    detection_time: NOW.toISOString(),
    event_onset_time: null,
    priority: "MEDIUM",
    status: "PENDING_VERIFICATION",
    contributing_sources: null,
    auto_verified: false,
    is_stale: false,
    unassignable: false,
    operator_id: null,
    guard_id: null,
    guard_outcome: null,
    dismissal_reason: null,
    reopened_at: null,
    notification_failed: false,
    correlation_id: null,
    created_at: NOW.toISOString(),
    updated_at: NOW.toISOString(),
    ...over,
  };
}

export const INCIDENTS: Incident[] = [
  // CRITICAL, auto-verified and dispatched on arrival (FR-M06-02a), weapon flagged.
  incident({
    incident_id: "9f2c41d0-0001-4a1b-9c1e-000000000001",
    crime_class: "Shooting",
    confidence: 0.94,
    weapon_signal: true,
    camera_id: "cam-01",
    detection_time: "2026-10-15T22:13:52Z",
    priority: "CRITICAL",
    status: "DISPATCHED",
    auto_verified: true,
  }),
  // A panic press: no model ran, so the source is printed instead of "0 %".
  incident({
    incident_id: "9f2c41d0-0002-4a1b-9c1e-000000000002",
    crime_class: "UNCLASSIFIED",
    source: "PANIC",
    confidence: 0,
    camera_id: "cam-05",
    detection_time: "2026-10-15T22:11:05Z",
    priority: "CRITICAL",
    status: "DISPATCHED",
    auto_verified: true,
  }),
  // A zone rule corroborated by the classifier (FR-M03-18): one incident, two sources.
  incident({
    incident_id: "9f2c41d0-0003-4a1b-9c1e-000000000003",
    crime_class: "Intrusion",
    source: "ZONE_RULE",
    confidence: 0,
    camera_id: "cam-03",
    zone_id: "zone-north",
    contributing_sources: ["ZONE_RULE", "MODEL"],
    detection_time: "2026-10-15T22:12:10Z",
    priority: "HIGH",
  }),
  // Verified, nobody on shift to send, and the notification fan-out failed.
  incident({
    incident_id: "9f2c41d0-0004-4a1b-9c1e-000000000004",
    crime_class: "Robbery",
    confidence: 0.88,
    camera_id: "cam-02",
    detection_time: "2026-10-15T22:06:15Z",
    priority: "HIGH",
    status: "VERIFIED",
    unassignable: true,
    notification_failed: true,
  }),
  incident({
    incident_id: "9f2c41d0-0005-4a1b-9c1e-000000000005",
    crime_class: "Fighting",
    confidence: 0.81,
    camera_id: "cam-05",
    zone_id: "zone-park",
    detection_time: "2026-10-15T22:10:40Z",
    priority: "HIGH",
  }),
  // A camera going dark is a security event (FR-M02-04a), raised by the system.
  incident({
    incident_id: "9f2c41d0-0006-4a1b-9c1e-000000000006",
    crime_class: "CAMERA_OFFLINE",
    source: "SYSTEM",
    confidence: 0,
    camera_id: "cam-08",
    detection_time: "2026-10-15T22:02:00Z",
    priority: "MEDIUM",
  }),
  // Tier-2 timed out (FR-M03-17), and the event reached triage late.
  incident({
    incident_id: "9f2c41d0-0007-4a1b-9c1e-000000000007",
    crime_class: "UNCLASSIFIED",
    confidence: 0.71,
    camera_id: "cam-07",
    detection_time: "2026-10-15T21:57:20Z",
    priority: "MEDIUM",
    is_stale: true,
  }),
  incident({
    incident_id: "9f2c41d0-0008-4a1b-9c1e-000000000008",
    crime_class: "Assault",
    confidence: 0.52,
    camera_id: "cam-06",
    detection_time: "2026-10-15T21:48:00Z",
    priority: "LOW",
  }),
];
