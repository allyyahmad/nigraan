/**
 * Canonical domain types for Nigraan mobile.
 *
 * Mirrors SRS_v2 §7.1 ERD and nigraan-frontend/src/types/index.ts verbatim.
 * These types match the FastAPI Pydantic models so swapping mocks → real API
 * requires only changing the baseUrl in lib/api.ts.
 *
 * SOURCE OF TRUTH: docs/SRS_v2.md Chapter 7 (v2.1). Do NOT diverge.
 */

// ─── Roles (5, locked per IDEA §5 + SCOPE §9.1) ──────────────────────────────
export type Role = 'OPERATOR' | 'SECURITY_COMMAND' | 'FIELD_GUARD' | 'ADMIN' | 'SOCIETY_MANAGER';

// ─── Interface language (per BO-7; Urdu renders RTL via I18nManager) ─────────
export type Language = 'EN' | 'UR';

/**
 * Crime classes (5 total) — but they do NOT all come from the same place.
 *
 * The Tier-2 temporal classifier assigns exactly FOUR classes. Intrusion is
 * raised by the deterministic zone-and-schedule rule engine with no model
 * involvement at all (BDR-003, FR-M03-08).
 *
 * Read `Incident.source` to tell them apart — never infer it from the class.
 */
export type ModelCrimeClass = 'Fighting' | 'Assault' | 'Robbery' | 'Shooting';

/**
 * `UNCLASSIFIED` is published when Tier-2 times out or is unavailable
 * (FR-M03-17) — Tier-1 is binary and cannot name a crime, so the anomaly is
 * reported honestly rather than guessed at. `CAMERA_OFFLINE` is raised by the
 * system when a stream goes dark (FR-M02-04a).
 */
export type CrimeClass = ModelCrimeClass | 'Intrusion' | 'UNCLASSIFIED' | 'CAMERA_OFFLINE';

/** What raised the incident (per Incident.source ERD column). */
export type IncidentSource = 'MODEL' | 'ZONE_RULE' | 'PANIC' | 'SYSTEM';

// ─── Priority (4, locked per FR-M06-02) ──────────────────────────────────────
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
  'FRIENDS_PLAYFUL' | 'CAMERA_ARTEFACT' | 'ANIMAL_VEHICLE' | 'LOW_VIDEO_QUALITY' | 'OTHER';

/**
 * What the guard actually found on scene (per Incident.guard_outcome).
 * Feeds the active-learning export alongside operator dismissals.
 */
export type GuardOutcome = 'REAL_INCIDENT' | 'NOTHING_FOUND' | 'ALREADY_RESOLVED';

// ─── Guard duty status (M11 specific) ────────────────────────────────────────
export type DutyStatus = 'ON_DUTY' | 'OFF_DUTY' | 'ON_SCENE';

// ─── Entities ─────────────────────────────────────────────────────────────────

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
  /**
   * The estate area this camera watches — free text since migration 018 (D36),
   * where it was a `zone_id` foreign key that meant something else: a polygon
   * belongs to one camera's frame, an area is shared by the cameras watching it.
   */
  area?: string;
  /** Ingest the camera's low-res sub-stream profile where available (FR-M02-01). */
  prefer_substream: boolean;
  frame_skip: number;
  status: CameraStatus;
  last_heartbeat?: string;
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
  detection_time: string;
  priority: Priority;
  status: IncidentStatus;
  /** Every branch that fired for this one occurrence (FR-M03-18). */
  contributing_sources?: IncidentSource[];
  /**
   * CRITICAL fast path (FR-M06-02a) — dispatched before human review. The
   * guard screen should make clear this arrived without a verification step.
   */
  auto_verified?: boolean;
  /** Replayed from a backlog — show detection_time, not arrival time. */
  is_stale?: boolean;
  guard_outcome?: GuardOutcome;
  notification_failed?: boolean;
  /** Propagated from detection through to notification delivery (NFR-OBS). */
  correlation_id: string;
  operator_id?: string;
  /** Guard assigned to this incident (populated after DISPATCHED). */
  guard_id?: string;

  // ── Derived display fields ─────────────────────────────────────────────────
  // NOT ERD columns. The API denormalises these onto the incident payload so
  // the guard screens can render without a second round-trip — which matters
  // because the guard may be on a degraded link. Do not add DB columns for them.
  /** GPS coords of the camera that detected the incident. */
  location_lat?: number;
  location_lng?: number;
  /** Human-readable zone or address label. */
  location_label?: string;
  /** Suspect description composed by the operator at dispatch time. */
  suspect_description?: string;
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
   * already-seen id is a no-op server-side (FR-M06-06).
   */
  client_action_id?: string;
  correlation_id?: string;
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
  status: 'PENDING' | 'SENT' | 'DELIVERED' | 'FAILED';
  retry_count: number;
}

// ─── Panic alert (M11) ────────────────────────────────────────────────────────
/**
 * What the server returns for a panic press. Read-only from the client's point
 * of view: `panic_id`, `user_id` and `ts` are all the server's to decide.
 */
export interface PanicAlert {
  panic_id: string;
  user_id: string;
  incident_id?: string | null;
  ts: string;
  lat?: number | null;
  lng?: number | null;
}

/**
 * What the client *sends* — FR-M11-07.
 *
 * **No `user_id` and no `panic_id`.** The mock accepted both and the screen
 * invented them; the real endpoint takes the presser from the bearer token and
 * mints the id itself. A client-chosen primary key is a client that can
 * overwrite somebody else's alarm.
 */
export interface PanicRequest {
  /** Optional: the server resolves the nearest camera from the guard's
   *  position, because a guard using this one-handed cannot be asked which
   *  camera covers where they are standing. */
  camera_id?: string;
  lat?: number;
  lng?: number;
  /** FR-M11-08's offline queue replays. One press must not become two CRITICAL
   *  incidents, so this is the idempotency key. */
  client_action_id: string;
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
/**
 * **No `guard_id`.** It used to carry one, because the mock accepted whatever
 * it was given. The real endpoint is first-person (`POST /guards/me/duty`) and
 * takes the subject from the bearer token — a body-supplied identity would let
 * any guard put a colleague on duty, or take them off it mid-incident.
 */
export interface DutyStatusUpdate {
  status: DutyStatus;
  /** An optional first fix, so going on duty and reporting a position is one
   *  request rather than two — the app does both at the same moment. */
  lat?: number;
  lng?: number;
  /** Idempotency key — see IncidentTransition. */
  client_action_id?: string;
}

// ─── Incident status transition payload ──────────────────────────────────────
export interface IncidentTransition {
  incident_id: string;
  new_status: IncidentStatus;
  /**
   * **`actor_id` is gone, not optional.** It used to be required here because
   * the mock accepted whatever it was told. The real server reads the actor
   * from the bearer token; a client-supplied one is a client claiming to be
   * somebody, and leaving the field in the type invites somebody to send it
   * again.
   */
  /**
   * REQUIRED. Generate ONE id per logical user action and reuse it for both
   * the live attempt and any offline-queued retry of that same action.
   *
   * Without this, a request that reached the server but whose response was
   * lost gets replayed by the offline queue and applies the transition twice.
   * The server treats a repeated id as a no-op returning the current incident
   * (FR-M06-06, workflow C4). Use `newActionId()` from lib/actionId.
   */
  client_action_id: string;
  notes?: string;
}

// ─── Offline queue entry ──────────────────────────────────────────────────────
export type OfflineActionType = 'INCIDENT_TRANSITION' | 'DUTY_STATUS' | 'PANIC_ALERT';

export interface OfflineQueueEntry {
  /** Local queue-row id. NOT the server idempotency key — that lives on the payload. */
  id: string;
  type: OfflineActionType;
  payload: IncidentTransition | DutyStatusUpdate | PanicRequest;
  queued_at: string;
  retry_count: number;
}
