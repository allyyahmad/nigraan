/**
 * Canonical domain types for Nigraan mobile.
 *
 * Mirrors SRS_v2 §7.1 ERD and nigraan-frontend/src/types/index.ts verbatim.
 * These types match the FastAPI Pydantic models so swapping mocks → real API
 * requires only changing the baseUrl in lib/api.ts.
 *
 * SOURCE OF TRUTH: docs/SRS_v2.md Chapter 7. Do NOT diverge.
 */

// ─── Roles (5, locked per IDEA §5 + SCOPE §9.1) ──────────────────────────────
export type Role =
  | 'OPERATOR'
  | 'SECURITY_COMMAND'
  | 'FIELD_GUARD'
  | 'ADMIN'
  | 'SOCIETY_MANAGER';

// ─── Crime classes (5, locked per IDEA §7) ───────────────────────────────────
export type CrimeClass =
  | 'Fighting'
  | 'Assault'
  | 'Robbery'
  | 'Shooting'
  | 'Intrusion';

// ─── Priority (4, locked per FR-M06-01) ──────────────────────────────────────
export type Priority = 'CRITICAL' | 'HIGH' | 'MEDIUM' | 'LOW';

/**
 * Incident state machine — MUST follow this exact sequence (FR-M06-02):
 *
 *   DETECTED → PENDING_VERIFICATION → VERIFIED → DISPATCHED
 *       → ACKNOWLEDGED → ON_SCENE → RESOLVED
 *
 * Exit branch: PENDING_VERIFICATION → DISMISSED
 */
export type IncidentStatus =
  | 'DETECTED'
  | 'PENDING_VERIFICATION'
  | 'VERIFIED'
  | 'DISPATCHED'
  | 'ACKNOWLEDGED'
  | 'ON_SCENE'
  | 'RESOLVED'
  | 'DISMISSED';

// ─── Camera health (per FR-M02-03) ───────────────────────────────────────────
export type CameraStatus = 'HEALTHY' | 'DEGRADED' | 'OFFLINE';

// ─── Notification channels ────────────────────────────────────────────────────
export type NotificationChannel = 'WHATSAPP' | 'SMS' | 'EMAIL' | 'FCM';

// ─── Dismissal reasons (bounded per FR-M07-06; free text NOT permitted) ──────
export type DismissalReason =
  | 'FRIENDS_PLAYFUL'
  | 'CAMERA_ARTEFACT'
  | 'ANIMAL_VEHICLE'
  | 'LOW_VIDEO_QUALITY'
  | 'OTHER';

// ─── Guard duty status (M11 specific) ────────────────────────────────────────
export type DutyStatus = 'ON_DUTY' | 'OFF_DUTY' | 'ON_SCENE';

// ─── Entities ─────────────────────────────────────────────────────────────────

export interface User {
  user_id: string;
  email: string;
  role: Role;
  full_name: string;
  badge?: string;
  is_active: boolean;
  fcm_token?: string;
  last_login?: string;
}

export interface Camera {
  camera_id: string;
  name: string;
  gps_lat: number;
  gps_lng: number;
  zone_id?: string;
  frame_skip: number;
  status: CameraStatus;
  last_heartbeat?: string;
  is_ptz_capable: boolean;
}

export interface Incident {
  incident_id: string;
  crime_class: CrimeClass;
  confidence: number;
  weapon_present: boolean;
  camera_id: string;
  detection_time: string;
  priority: Priority;
  status: IncidentStatus;
  /** GPS coords of the camera that detected the incident */
  location_lat?: number;
  location_lng?: number;
  /** Zone or address label */
  location_label?: string;
  /** Textual suspect description produced by AI or operator */
  suspect_description?: string;
  notification_failed?: boolean;
  flagged_for_active_learning?: boolean;
  /** Guard assigned to this incident (populated after DISPATCHED) */
  assigned_guard_id?: string;
}

export interface IncidentEvent {
  event_id: string;
  incident_id: string;
  event_type: string;
  actor_id: string;
  actor_role: Role;
  ts: string;
  prev_status: IncidentStatus | null;
  new_status: IncidentStatus;
  notes?: string;
}

export interface EvidenceRecord {
  evidence_id: string;
  incident_id: string;
  clip_url: string;
  keyframe_urls: string[];
  is_blurred: boolean;
  uploaded_at: string;
}

export interface Notification {
  notif_id: string;
  incident_id: string;
  channel: NotificationChannel;
  recipient: string;
  sent_at?: string;
  delivered_at?: string;
  status: 'PENDING' | 'SENT' | 'DELIVERED' | 'FAILED';
  retry_count: number;
}

// ─── Panic alert (M11) ────────────────────────────────────────────────────────
export interface PanicAlert {
  panic_id: string;
  guard_id: string;
  ts: string;
  gps_lat?: number;
  gps_lng?: number;
  resolved: boolean;
}

// ─── Auth payloads (M01) ─────────────────────────────────────────────────────
export interface LoginRequest {
  email: string;
  password: string;
}

export interface LoginResponse {
  access_token: string;
  refresh_token: string;
  user: User;
}

// ─── Guard status update payload ──────────────────────────────────────────────
export interface DutyStatusUpdate {
  guard_id: string;
  status: DutyStatus;
  ts: string;
}

// ─── Incident status transition payload ──────────────────────────────────────
export interface IncidentTransition {
  incident_id: string;
  new_status: IncidentStatus;
  actor_id: string;
  notes?: string;
}

// ─── Offline queue entry ──────────────────────────────────────────────────────
export type OfflineActionType = 'INCIDENT_TRANSITION' | 'DUTY_STATUS' | 'PANIC_ALERT';

export interface OfflineQueueEntry {
  id: string;
  type: OfflineActionType;
  payload: IncidentTransition | DutyStatusUpdate | PanicAlert;
  queued_at: string;
  retry_count: number;
}
