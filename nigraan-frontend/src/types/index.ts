/**
 * Canonical domain types for Nigraan.
 *
 * **Every type here is an alias of a schema generated from the live OpenAPI
 * document** (`api.ts`, produced by `pnpm types:api`). Nothing in this file
 * declares a field.
 *
 * That is a change from how it used to work, and the reason is that the old
 * version had already drifted. It carried a `person_id` the API has never
 * returned, was missing `event_onset_time`, `created_at` and `updated_at`, and
 * declared `correlation_id` as required where the API returns it nullable — all
 * while the header said "Do NOT diverge". A hand-written mirror of a contract
 * diverges silently: nothing fails, the compiler agrees with you, and the
 * disagreement surfaces at runtime against real data.
 *
 * What this file adds, and `api.ts` cannot, is **why**. The generator knows
 * `source` is one of four strings; it does not know that reading it is the only
 * way to tell a rule-raised Intrusion from a model detection, or that getting
 * that wrong undoes BDR-003. Those notes are the point of this layer.
 *
 * If a type here stops compiling, the contract changed. Read the diff in
 * `api.ts` rather than editing around it.
 */

import type { components } from "./api";

type S = components["schemas"];

// ─── Vocabulary ───────────────────────────────────────────────────────────

/** The five roles (IDEA §5, SCOPE §9.1). */
export type Role = S["UserRole"];

/** Interface language. Urdu renders RTL (BO-7). */
export type Language = S["Language"];

/**
 * Everything an incident can be about — and they do **not** all come from the
 * same place.
 *
 * The Tier-2 classifier assigns exactly **four**: Fighting, Assault, Robbery,
 * Shooting. `Intrusion` is raised by the deterministic zone-and-schedule rule
 * with no model involved (BDR-003). `UNCLASSIFIED` is what M06 records when
 * Tier-2 timed out or had no weights (FR-M03-17) — an honest "something
 * happened and we could not name it", not a class. `CAMERA_OFFLINE` is a
 * camera-loss event (FR-M02-04a): losing sight of a place is a security fact.
 *
 * Read `Incident.source` to tell them apart. Never infer origin from the class.
 */
export type CrimeClass = S["CrimeClass"];

/** The four classes the learned model may output (BDR-002). */
export type ModelCrimeClass = Extract<CrimeClass, "Fighting" | "Assault" | "Robbery" | "Shooting">;

/** What raised the incident. The discriminator BDR-003 turns on. */
export type IncidentSource = S["IncidentSource"];

/**
 * Priority, which decides **routing** and not merely sort order (BDR-008).
 * CRITICAL is created already VERIFIED; HIGH reaches operator and command
 * together; MEDIUM is operator-only; LOW is logged and surfaced to nobody.
 */
export type Priority = S["IncidentPriority"];

/** All eight lifecycle states. `DISMISSED` is not terminal — FR-M06-13 allows
 * a reopen within 24 hours. */
export type IncidentStatus = S["IncidentStatus"];

/** Camera health (FR-M02-03). Note the spelling: the backend says `HEALTHY`,
 * not `online`. */
export type CameraStatus = S["CameraStatus"];

/** Bounded dismissal reasons (FR-M07-06). Free text is not permitted, because
 * the active-learning export cannot group, count or label it. */
export type DismissalReason = S["DismissalReason"];

/** Why a guard declined an assignment (FR-M06-17). A different question from
 * `DismissalReason`, and deliberately a different field. */
export type RejectionReason = S["RejectionReason"];

/** What the guard actually found. The only ground truth the system ever
 * receives from the field, and what M10 measures real precision against. */
export type GuardOutcome = S["GuardOutcome"];

// ─── Entities ─────────────────────────────────────────────────────────────

/**
 * An incident as the API returns it.
 *
 * Six fields the operator UI has historically not modelled, and each is a
 * requirement rather than a nicety:
 *
 * - `source` — BDR-003. The only way to see that an Intrusion came from a rule.
 * - `auto_verified` — FR-M06-02b requires a **Recall** action while this is true.
 * - `is_stale` — FR-M06-14 forbids showing a replayed backlog item as live.
 * - `weapon_signal` — BDR-007. Annotates; never raises an alert alone.
 * - `contributing_sources` — FR-M03-18. One occurrence, one row, both origins.
 * - `unassignable` — FR-M06-04b. Nobody is coming, and it must be visible.
 */
export type Incident = S["IncidentOut"];

/** An incident with its append-only timeline. */
export type IncidentDetail = S["IncidentDetail"];

/**
 * One entry in that timeline.
 *
 * `actor_id` is **nullable**: routing on creation and timeout escalation are
 * not things a person did, and `actor_role` says `SYSTEM` for those.
 */
export type IncidentEvent = S["IncidentEventOut"];

export type PaginatedIncidents = S["PaginatedIncidents"];

/** The body of `POST /incidents/{id}/transitions` — the single endpoint every
 * state change goes through (FR-M06-05). */
export type TransitionRequest = S["TransitionRequest"];

export type Camera = S["CameraOut"];
/** FR-M13-05: the AI configuration, and whether the running pipeline has applied it. */
export type AIConfig = S["AIConfigOut"];
export type AIConfigUpdate = S["AIConfigUpdate"];
/** The administrator's camera forms (B3); the addresses are write-only (FR-M02-05). */
export type CameraCreate = S["CameraCreate"];
export type CameraUpdate = S["CameraUpdate"];
export type ConnectionResult = S["ConnectionResult"];

export type User = S["UserOut"];

export type LoginRequest = S["LoginRequest"];
export type RefreshRequest = S["RefreshRequest"];

/**
 * What `POST /auth/login` returns: **tokens only, no user.**
 *
 * The client follows up with `/auth/me`. That is not an oversight to paper over
 * client-side — the role that gates every surface comes from the database row
 * on each request, so a token minted before a demotion cannot carry the old
 * role around inside a cached login response.
 */
export type TokenPair = S["TokenPair"];

/**
 * The web session (`/auth/session`, NFR-SEC-4). The tokens are `HttpOnly`
 * cookies the page never sees; this is what it gets instead: the user, the
 * CSRF token to echo on every state-changing request, and when to refresh.
 */
export type Session = S["SessionOut"];
/** The password was right; the second factor is still to give (FR-M01-12). */
export type SecondFactorStep = S["SecondFactorStep"];
export type EnrolmentStart = S["EnrolmentStart"];
export type EnrolmentDone = S["EnrolmentDone"];
/** The session's limits after the page reported interaction (FR-M01-17). */
export type SessionActivity = S["SessionActivity"];

/** `GET /system/status` (B12): what every dashboard's header needs on load. */
export type SystemStatus = S["SystemStatus"];
export type Uplink = S["UplinkOut"];
/** B5: the administrator's service health (FR-M13-07). */
export type Health = S["HealthOut"];
/** FR-M13-08/08a: the backups on the secondary disk. */
export type BackupStatus = S["BackupStatusOut"];
/** B4: the audit log browser (FR-M13-06). */
export type AuditPage = S["AuditPage"];
export type AuditEntry = S["AuditEntry"];

/** The administrator's accounts screen (B2, FR-M13-02). Deactivated, never deleted. */
export type Account = S["AccountOut"];
export type AccountCreate = S["AccountCreate"];
export type AccountUpdate = S["AccountUpdate"];
/** A person replacing their password (FR-M01-19). */
export type PasswordChange = S["PasswordChange"];
/** A new account, and for an invitation by email, whether it went. */
export type AccountCreated = S["AccountCreated"];
/** An invitation sent again to someone who has not signed in yet. */
export type InvitationSent = S["InvitationSent"];
/** How the server sends email, for the System screen. */
export type EmailSetup = S["EmailSetup"];
export type EmailTestResult = S["EmailTestResult"];
/** Who an emailed link (an invitation or a password reset) is for, while it works. */
export type LinkInfo = S["LinkInfo"];
/** A password chosen from an emailed link. */
export type PasswordFromLinkDone = S["PasswordFromLinkDone"];

// ─── Zones (M03/M13) ──────────────────────────────────────────────────────

/**
 * A restricted area, as a polygon in **one camera's normalised frame**.
 *
 * `polygon` is `[[x, y], ...]` with every value in [0, 1] — not pixels.
 * FR-M02-03 lets ingestion switch to a camera's sub-stream at a different
 * resolution, and a polygon stored in pixels would silently describe a
 * different region of the scene the moment it did.
 *
 * `camera_id` is what makes those coordinates mean anything, and it is
 * nullable: a zone can be drafted before it is aimed, and one without a camera
 * is **never evaluated** rather than being tested against every camera. The
 * editor must therefore make aiming part of saving, not an optional extra.
 */
export type Zone = S["ZoneOut"];
export type ZoneCreate = S["ZoneCreate"];
export type ZoneUpdate = S["ZoneUpdate"];

/**
 * One armed window: weekdays plus a start and an end time. A zone is active
 * when **any** of its windows matches, which is what makes "weeknights and all
 * weekend" two entries rather than one awkward one.
 *
 * **`days` is `0 = Sunday`**, matching JavaScript's `Date.getDay()` — the
 * backend converts Python's `weekday()` specifically so the two cannot
 * disagree about which day a stored number means. Use `getDay()` directly and
 * never subtract.
 *
 * And `days` refers to **the day the window starts**. `22:00–06:00` listed for
 * Monday is armed from Monday 22:00 until Tuesday 06:00; it is *not* armed on
 * Tuesday evening. The editor has to say this, because "the overnight shift"
 * is the single most likely thing anyone configures and the wrong reading arms
 * the wrong night.
 */
export type ZoneSchedule = S["ZoneSchedule"];

// ─── Analytics (M10) ──────────────────────────────────────────────────────

/**
 * The gatekeeper funnel — FR-M10-03, and how SC-2/SC-3 get checked rather than
 * asserted.
 *
 * `stages` carries only the stages that have data. A stage absent from the list
 * was never reached; a stage present with `frames_passed: 0` dropped everything
 * it saw. Rendering the first as a zero-height bar makes it indistinguishable
 * from the second, which is why the API omits rather than zeroes.
 */
export type GatekeeperFunnel = S["FunnelResponse"];
export type GatekeeperFunnelStage = S["FunnelStage"];

/** The cascade stages, in the order frames meet them. */
export type GatekeeperStage = S["GatekeeperStage"];

// ─── Helpers the UI needs and the contract does not carry ─────────────────

/** Statuses an incident can no longer move on from by itself. */
export const TERMINAL_STATUSES = ["RESOLVED"] as const satisfies readonly IncidentStatus[];

/** Display order for the queue: most urgent first. */
export const PRIORITY_ORDER = ["CRITICAL", "HIGH", "MEDIUM", "LOW"] as const satisfies readonly Priority[];

/** Lifecycle order, for rendering a timeline or a progress rail. `DISMISSED`
 * is deliberately absent — it is a branch, not a stage. */
export const LIFECYCLE_ORDER = [
  "DETECTED",
  "PENDING_VERIFICATION",
  "VERIFIED",
  "DISPATCHED",
  "ACKNOWLEDGED",
  "ON_SCENE",
  "RESOLVED",
] as const satisfies readonly IncidentStatus[];

/** The cascade in funnel order, for laying out the chart. `TIER1`/`TIER2` are
 * members of the enum but no stage reports them yet — the learned path is task
 * 5.5 — so they are listed and will simply be absent from the response. */
export const CASCADE_ORDER = [
  "FRAME_SKIP",
  "MOTION",
  "PERSON",
  "CHAOS",
  "TIER1",
  "TIER2",
] as const satisfies readonly GatekeeperStage[];
