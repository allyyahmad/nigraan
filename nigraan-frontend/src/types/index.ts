/**
 * Canonical domain types for Nigraan.
 *
 * Mirrors SRS_v2 §7.1 ERD verbatim. These types must match the eventual
 * FastAPI Pydantic models so the swap from mocks to real API is field-compatible.
 *
 * SOURCE OF TRUTH: docs/SRS_v2.md Chapter 7. Do NOT diverge.
 */

// ─── Roles (5, locked per IDEA §5 + SCOPE §9.1) ───────────────────────────
export type Role =
  | 'OPERATOR'
  | 'SECURITY_COMMAND'
  | 'FIELD_GUARD'
  | 'ADMIN'
  | 'SOCIETY_MANAGER';

// ─── Crime classes (5, locked per IDEA §7) ────────────────────────────────
export type CrimeClass =
  | 'Fighting'
  | 'Assault'
  | 'Robbery'
  | 'Shooting'
  | 'Intrusion';

// ─── Priority (4, locked per FR-M06-01) ───────────────────────────────────
export type Priority = 'CRITICAL' | 'HIGH' | 'MEDIUM' | 'LOW';

// ─── Incident state machine (8 states + DISMISSED branch, locked per FR-M06-02) ──
export type IncidentStatus =
  | 'DETECTED'
  | 'PENDING_VERIFICATION'
  | 'VERIFIED'
  | 'DISPATCHED'
  | 'ACKNOWLEDGED'
  | 'ON_SCENE'
  | 'RESOLVED'
  | 'DISMISSED';

// ─── Camera health (per FR-M02-03) ────────────────────────────────────────
export type CameraStatus = 'HEALTHY' | 'DEGRADED' | 'OFFLINE';

// ─── Notification channels (per Notification.channel ERD) ─────────────────
export type NotificationChannel = 'WHATSAPP' | 'SMS' | 'EMAIL' | 'FCM';

// ─── Bounded dismissal reasons (per FR-M07-06; free text NOT permitted) ───
export type DismissalReason =
  | 'FRIENDS_PLAYFUL'
  | 'CAMERA_ARTEFACT'
  | 'ANIMAL_VEHICLE'
  | 'LOW_VIDEO_QUALITY'
  | 'OTHER';

// ─── Entities (subset needed for 30% milestone) ───────────────────────────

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
  notification_failed?: boolean;
  flagged_for_active_learning?: boolean;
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

export interface PersonSighting {
  sighting_id: string;
  person_id: string;
  camera_id: string;
  ts: string;
  snapshot_url: string;
  cosine_score?: number;
  is_new_identity: boolean;
  incident_id?: string;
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

// ─── Auth payloads (M01) ──────────────────────────────────────────────────
export interface LoginRequest {
  email: string;
  password: string;
}

export interface LoginResponse {
  access_token: string;
  refresh_token: string;
  user: User;
}
