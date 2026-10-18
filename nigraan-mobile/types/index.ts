/**
 * The shapes the guard app exchanges with the edge server, as the server
 * serves them (`nigraan-backend/app/schemas/guard.py`, `auth.py`). The earlier
 * types described a mock's contract, with fields the server never sent.
 */

export type Role = 'OPERATOR' | 'SECURITY_COMMAND' | 'FIELD_GUARD' | 'ADMIN' | 'SOCIETY_MANAGER';
export type Language = 'EN' | 'UR';
export type Priority = 'CRITICAL' | 'HIGH' | 'MEDIUM' | 'LOW';
export type DutyStatus = 'ON_DUTY' | 'OFF_DUTY' | 'ON_SCENE';

export type IncidentStatus =
  | 'DETECTED'
  | 'PENDING_VERIFICATION'
  | 'VERIFIED'
  | 'DISPATCHED'
  | 'ACKNOWLEDGED'
  | 'ON_SCENE'
  | 'RESOLVED'
  | 'DISMISSED';

/** What the guard found (FR-M11-06). */
export type GuardOutcome = 'REAL_INCIDENT' | 'NOTHING_FOUND' | 'ALREADY_RESOLVED';

/** Why a guard cannot go (FR-M11-05, FR-M06-17). */
export type RejectionReason = 'ALREADY_ENGAGED' | 'TOO_FAR' | 'OFF_DUTY' | 'NEEDS_BACKUP' | 'OTHER';

/** `GET /auth/me`. */
export interface User {
  user_id: string;
  email: string;
  role: Role;
  full_name: string;
  badge_number: string;
  language: Language;
  must_change_password: boolean;
}

/** `POST /auth/login`, `POST /auth/refresh`. */
export interface TokenPair {
  access_token: string;
  refresh_token: string;
}

/** `GET /guards/me/incidents`: an assignment, with where to go. */
export interface Assignment {
  incident_id: string;
  camera_id: string;
  crime_class: string;
  priority: Priority;
  status: IncidentStatus;
  source: string;
  detection_time: string;
  guard_id: string | null;
  /** From the server's state machine; the app keeps no copy of its own. */
  allowed_transitions: IncidentStatus[];
  camera_name: string | null;
  camera_area: string | null;
  lat: number | null;
  lng: number | null;
}

/** `GET` and `POST /guards/me/duty`. */
export interface DutyState {
  user_id: string;
  full_name: string;
  duty_status: DutyStatus;
  last_position_at: string | null;
  position_fresh: boolean;
}

/** `POST /incidents/{id}/transitions`, as the guard uses it. */
export interface Transition {
  incident_id: string;
  to: IncidentStatus;
  guard_outcome?: GuardOutcome;
  rejection_reason?: RejectionReason;
  /** One per logical action, reused on retry, so a replay cannot apply twice (FR-M06-06). */
  client_action_id: string;
}

export interface PanicRequest {
  lat?: number;
  lng?: number;
  client_action_id: string;
}

export interface PanicAlert {
  panic_id: string;
  incident_id: string | null;
  ts: string;
}
