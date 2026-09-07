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

/** `POST /auth/refresh` returns a fresh access token; the refresh token
 * rotates separately. */
export type AccessTokenResponse = S["AccessTokenResponse"];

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
