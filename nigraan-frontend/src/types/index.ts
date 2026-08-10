/**
 * Canonical domain types for Nigraan.
 *
 * Mirrors SRS_v2 §7.1 ERD verbatim. These types must match the eventual
 * FastAPI Pydantic models so the swap from mocks to real API is field-compatible.
 *
 * SOURCE OF TRUTH: docs/SRS_v2.md Chapter 7 (v2.1). Do NOT diverge.
 */

// ─── Roles (5, locked per IDEA §5 + SCOPE §9.1) ───────────────────────────
export type Role = "OPERATOR" | "SECURITY_COMMAND" | "FIELD_GUARD" | "ADMIN" | "SOCIETY_MANAGER";

// ─── Interface language (per BO-7; Urdu renders RTL) ──────────────────────
export type Language = "EN" | "UR";

/**
 * Crime classes (5 total) — but they do NOT all come from the same place.
 *
 * The Tier-2 temporal classifier assigns exactly FOUR classes. Intrusion is
 * raised by the deterministic zone-and-schedule rule engine with no model
 * involvement at all (BDR-003, FR-M03-08).
 *
 * Read `Incident.source` to tell them apart — never infer it from the class.
 */
export type ModelCrimeClass = "Fighting" | "Assault" | "Robbery" | "Shooting";

/**
 * Everything an incident can be about.
 *
 * `UNCLASSIFIED` is published when Tier-2 times out, errors, or has no loaded
 * model (FR-M03-17). Tier-1 is binary and cannot name a crime, so there is no
 * "fall back to Tier-1" — the anomaly is reported honestly as unclassified.
 *
 * `CAMERA_OFFLINE` is raised by the system when a stream goes dark: a camera
 * stops producing frames because it broke or because somebody stopped it, and
 * both warrant a response (FR-M02-04a).
 */
export type CrimeClass = ModelCrimeClass | "Intrusion" | "UNCLASSIFIED" | "CAMERA_OFFLINE";

/** What raised the incident (per Incident.source ERD column). */
export type IncidentSource = "MODEL" | "ZONE_RULE" | "PANIC" | "SYSTEM";

// ─── Priority (4, locked per FR-M06-02) ───────────────────────────────────
export type Priority = "CRITICAL" | "HIGH" | "MEDIUM" | "LOW";

// ─── Incident state machine (8 states incl. DISMISSED branch, per FR-M06-02) ──
export type IncidentStatus =
  | "DETECTED"
  | "PENDING_VERIFICATION"
  | "VERIFIED"
  | "DISPATCHED"
  | "ACKNOWLEDGED"
  | "ON_SCENE"
  | "RESOLVED"
  | "DISMISSED";

// ─── Camera health (per FR-M02-03) ────────────────────────────────────────
export type CameraStatus = "HEALTHY" | "DEGRADED" | "OFFLINE";

// ─── Notification channels (per Notification.channel ERD) ─────────────────
export type NotificationChannel = "WHATSAPP" | "SMS" | "EMAIL" | "FCM";

// ─── Bounded dismissal reasons (per FR-M07-06; free text NOT permitted) ───
export type DismissalReason =
  "FRIENDS_PLAYFUL" | "CAMERA_ARTEFACT" | "ANIMAL_VEHICLE" | "LOW_VIDEO_QUALITY" | "OTHER";

/**
 * What the guard actually found on scene (per Incident.guard_outcome).
 * Feeds the active-learning export alongside operator dismissals.
 */
export type GuardOutcome = "REAL_INCIDENT" | "NOTHING_FOUND" | "ALREADY_RESOLVED";

// ─── Entities ─────────────────────────────────────────────────────────────

export interface User {
  user_id: string;
  email: string;
  role: Role;
  full_name: string;
  badge?: string;
  /** Drives i18n and RTL layout. Defaults to 'EN'. */
  language: Language;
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
  /** Ingest the camera's low-res sub-stream profile where available (FR-M02-01). */
  prefer_substream: boolean;
  frame_skip: number;
  status: CameraStatus;
  last_heartbeat?: string;
}

/**
 * A drawn region with an active schedule. Intrusion is a predicate over
 * (person, place, time) evaluated here — not a learned visual class.
 */
export interface Zone {
  zone_id: string;
  name: string;
  /** Polygon vertices in normalised frame coords, [[x, y], ...]. */
  polygon: [number, number][];
  active_schedule: ZoneSchedule[];
  default_priority: Priority;
  /** Guard zones suppress weapon signals during a registered shift (FR-M03-10). */
  is_guard_zone: boolean;
  is_active: boolean;
}

export interface ZoneSchedule {
  /** 0 = Sunday … 6 = Saturday. */
  days: number[];
  /** 24h 'HH:MM'. A window may wrap midnight. */
  start_time: string;
  end_time: string;
}

export interface Incident {
  incident_id: string;
  crime_class: CrimeClass;
  /** MODEL | ZONE_RULE | PANIC — the only reliable way to know its origin. */
  source: IncidentSource;
  /** Model confidence. Not meaningful when source is ZONE_RULE or PANIC. */
  confidence: number;
  /**
   * A weapon was detected and not suppressed. Raises priority by one level
   * and annotates evidence — it never raises an incident alone (FR-M03-11).
   */
  weapon_signal: boolean;
  camera_id: string;
  zone_id?: string;
  person_id?: string;
  detection_time: string;
  priority: Priority;
  status: IncidentStatus;
  /**
   * Every branch that fired for this one real occurrence. Where a zone rule
   * and the classifier both trigger within the correlation window, ONE
   * incident is raised carrying both (FR-M03-18) — one event in the world
   * should be one row on the operator's screen.
   */
  contributing_sources?: IncidentSource[];
  /**
   * CRITICAL fast path (FR-M06-02a): created already VERIFIED and dispatched,
   * with human review after rather than before. The UI must show a Recall
   * action whenever this is true.
   */
  auto_verified?: boolean;
  /** Replayed from a consumer backlog — show detection_time, exclude from response metrics. */
  is_stale?: boolean;
  /** Escalation found no on-duty guard to assign (FR-M06-04b). */
  unassignable?: boolean;
  guard_outcome?: GuardOutcome;
  dismissal_reason?: DismissalReason;
  /** Set when a dismissal was reversed within the 24 h window (FR-M06-13). */
  reopened_at?: string;
  notification_failed?: boolean;
  /** Propagated from detection through to notification delivery (NFR-OBS). */
  correlation_id: string;
  operator_id?: string;
  guard_id?: string;
}

/**
 * A window during which a camera was not recording (FR-M02-04b).
 * Exists so the system can answer "were we blind here?" — the first question
 * asked after any incident it failed to catch.
 */
export interface CoverageGap {
  gap_id: string;
  camera_id: string;
  gap_start: string;
  /** Null while the gap is ongoing. */
  gap_end?: string;
  cause: "OFFLINE" | "DEGRADED" | "DISABLED";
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
  /**
   * Client-generated idempotency key. A replayed transition carrying an
   * already-seen id is a no-op server-side (FR-M06-06). Required for any
   * transition that may originate from an offline client.
   */
  client_action_id?: string;
  correlation_id: string;
  notes?: string;
}

export interface EvidenceRecord {
  evidence_id: string;
  incident_id: string;
  clip_url: string;
  keyframe_urls: string[];
  is_blurred: boolean;
  /** Buffer held less than the full pre/post window — clip is truncated. */
  is_partial: boolean;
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
  /** Makes partition-mode queue replay safe to repeat (FR-M06-06). */
  idempotency_key: string;
  queued_at: string;
  sent_at?: string;
  delivered_at?: string;
  status: "PENDING" | "SENT" | "DELIVERED" | "FAILED";
  retry_count: number;
}

/**
 * An operator reporting something the pipeline missed (FR-M07-08).
 * This is how real-world recall gets measured — the cascade's own logs
 * can only ever report what it already caught.
 */
export interface MissedDetection {
  missed_id: string;
  user_id: string;
  camera_id: string;
  event_ts: string;
  crime_class: CrimeClass;
  /** Extracted from the rolling frame buffer at report time. */
  clip_url?: string;
  exported: boolean;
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
