/**
 * Mock data for nigraan-mobile 30% milestone.
 *
 * Shapes are field-compatible with SRS_v2 §7.1 ERD.
 * Swap: change lib/api.ts baseUrl to real backend — no shape changes needed.
 */

import type { User, Incident, PanicAlert, IncidentEvent } from '../types';

// ─── Mock guard user ──────────────────────────────────────────────────────────
export const MOCK_GUARD: User = {
  user_id: 'guard-001',
  email: 'guard@nigraan.io',
  role: 'FIELD_GUARD',
  full_name: 'Ali Raza',
  // Urdu by default — guards are the cohort least comfortable in English,
  // so the RTL path stays exercised in dev instead of rotting.
  language: 'UR',
  badge: 'FG-042',
  is_active: true,
  fcm_token: 'fcm-mock-token-abc123',
  last_login: '2026-05-06T08:00:00Z',
};

// ─── Mock incidents dispatched to this guard ──────────────────────────────────
export const MOCK_INCIDENTS: Incident[] = [
  {
    incident_id: 'inc-001',
    crime_class: 'Robbery',
    source: 'MODEL',
    confidence: 0.91,
    weapon_signal: true,
    camera_id: 'cam-block-a-01',
    detection_time: '2026-05-06T09:15:00Z',
    priority: 'CRITICAL',
    status: 'DISPATCHED',
    correlation_id: 'corr-inc-001',
    location_lat: 31.5204,
    location_lng: 74.3587,
    location_label: 'Block A — Main Gate',
    suspect_description:
      'Male, ~25-30 yrs, dark jacket, carrying a bag. Approached the ATM kiosk at 09:14. Weapon suspected under jacket.',
    guard_id: 'guard-001',
  },
  {
    incident_id: 'inc-002',
    crime_class: 'Intrusion',
    // Raised by the zone rule engine, not the classifier — hence confidence 1.
    // A rule either fired or it did not; there is no probability to report.
    source: 'ZONE_RULE',
    confidence: 1,
    weapon_signal: false,
    camera_id: 'cam-perimeter-03',
    zone_id: 'zone-south-perimeter',
    detection_time: '2026-05-06T08:47:00Z',
    priority: 'HIGH',
    status: 'ACKNOWLEDGED',
    correlation_id: 'corr-inc-002',
    location_lat: 31.5198,
    location_lng: 74.3601,
    location_label: 'Perimeter — South Wall Camera 3',
    suspect_description:
      'Two individuals, both wearing hoodies. Scaled the perimeter wall near the south boundary. No visible weapon.',
    guard_id: 'guard-001',
  },
  {
    incident_id: 'inc-003',
    crime_class: 'Fighting',
    source: 'MODEL',
    confidence: 0.85,
    weapon_signal: false,
    camera_id: 'cam-park-02',
    detection_time: '2026-05-06T07:30:00Z',
    priority: 'MEDIUM',
    status: 'RESOLVED',
    guard_outcome: 'ALREADY_RESOLVED',
    correlation_id: 'corr-inc-003',
    location_lat: 31.5211,
    location_lng: 74.3573,
    location_label: 'Community Park — Camera 2',
    suspect_description:
      'Altercation between three individuals near the park benches. Situation de-escalated by the time guard arrived.',
    guard_id: 'guard-001',
  },
];

// ─── Mock incident events (audit trail for inc-001) ───────────────────────────
export const MOCK_INCIDENT_EVENTS: IncidentEvent[] = [
  {
    event_id: 'evt-001',
    incident_id: 'inc-001',
    event_type: 'STATUS_CHANGE',
    actor_id: 'system',
    actor_role: 'OPERATOR',
    ts: '2026-05-06T09:15:02Z',
    prev_status: null,
    new_status: 'DETECTED',
  },
  {
    event_id: 'evt-002',
    incident_id: 'inc-001',
    event_type: 'STATUS_CHANGE',
    actor_id: 'operator-001',
    actor_role: 'OPERATOR',
    ts: '2026-05-06T09:15:45Z',
    prev_status: 'DETECTED',
    new_status: 'PENDING_VERIFICATION',
  },
  {
    event_id: 'evt-003',
    incident_id: 'inc-001',
    event_type: 'STATUS_CHANGE',
    actor_id: 'operator-001',
    actor_role: 'OPERATOR',
    ts: '2026-05-06T09:16:10Z',
    prev_status: 'PENDING_VERIFICATION',
    new_status: 'VERIFIED',
  },
  {
    event_id: 'evt-004',
    incident_id: 'inc-001',
    event_type: 'STATUS_CHANGE',
    actor_id: 'cmd-001',
    actor_role: 'SECURITY_COMMAND',
    ts: '2026-05-06T09:16:30Z',
    prev_status: 'VERIFIED',
    new_status: 'DISPATCHED',
    notes: 'Guard Ali Raza (FG-042) dispatched to Block A.',
  },
];

// `MOCK_PANIC_ALERT` was removed with the mock transport (task 4.9). Nothing
// referenced it once the API slice talked to the real server, and its
// coordinates were **Lahore** (31.52, 74.36) while the estate it was standing
// in for is in Islamabad — a fixture nobody had looked at closely.

// ─── Mock credentials (for demo login) ────────────────────────────────────────
export const MOCK_CREDENTIALS = {
  email: 'guard@nigraan.io',
  password: 'guard123',
};

export const MOCK_LOGIN_RESPONSE = {
  access_token: 'mock-access-token-xyz',
  refresh_token: 'mock-refresh-token-abc',
  user: MOCK_GUARD,
};
