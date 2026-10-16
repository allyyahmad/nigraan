import type { Camera, Incident, IncidentStatus, Priority } from "@/types";
import { PRIORITY_ORDER } from "@/types";

/**
 * The display layer between the contract and the components.
 *
 * The API returns `camera_id`; an operator needs "Main gate — entry". That join
 * is derived data, computed here from two live queries — **not** a fixture, and
 * not a field invented on the client.
 *
 * **Nothing in this file derives priority.** Two functions used to. A
 * `PRIORITY_FLOOR` table in `useLiveAlerts` mapped crime class straight to
 * priority, and `priorityForConfidence` here mapped confidence to priority with
 * a *third* set of thresholds — inventing CRITICAL at 0.95 confidence, which
 * the server never does, because CRITICAL requires a corroborating weapon
 * signal or a panic press (BDR-008). Three implementations of FR-M06-02, two of
 * them in the browser, all disagreeing. Priority is assigned once, by the
 * Triage consumer, from `(crime_class, confidence, weapon_signal)`. The client
 * displays what it is told.
 */

export interface IncidentView extends Incident {
  /** Resolved from the cameras query; falls back to the id if the camera has
   *  been deleted, which is visible rather than blank. */
  cameraName: string;
  /** Zones have no endpoint until Phase 3, so this is the id or a dash. Better
   *  an honest placeholder than a fabricated zone name. */
  zoneLabel: string;
}

export function toView(incident: Incident, cameras: readonly Camera[] | undefined): IncidentView {
  const camera = cameras?.find((c) => c.camera_id === incident.camera_id);
  return {
    ...incident,
    cameraName: camera?.name ?? incident.camera_id.slice(0, 8),
    zoneLabel: incident.zone_id ? incident.zone_id.slice(0, 8) : "No zone",
  };
}

export function toViews(
  incidents: readonly Incident[] | undefined,
  cameras: readonly Camera[] | undefined,
): IncidentView[] {
  return (incidents ?? []).map((i) => toView(i, cameras));
}

// ─── Ordering ─────────────────────────────────────────────────────────────

const PRIORITY_RANK: Record<Priority, number> = Object.fromEntries(
  PRIORITY_ORDER.map((p, i) => [p, i]),
) as Record<Priority, number>;

/** Most urgent first, then most recent. Sorting only — never re-deriving. */
export function sortIncidents<T extends Incident>(incidents: readonly T[]): T[] {
  return [...incidents].sort((a, b) => {
    const byPriority = PRIORITY_RANK[a.priority] - PRIORITY_RANK[b.priority];
    if (byPriority !== 0) return byPriority;
    return new Date(b.detection_time).getTime() - new Date(a.detection_time).getTime();
  });
}

// ─── Predicates the UI needs, each tied to a requirement ──────────────────

/** Statuses that still want an operator. `DETECTED` is included: an incident
 *  the triage consumer has not routed yet is still unhandled. */
const OPEN: readonly IncidentStatus[] = [
  "DETECTED",
  "PENDING_VERIFICATION",
  "VERIFIED",
  "DISPATCHED",
  "ACKNOWLEDGED",
  "ON_SCENE",
];

export const isOpen = (i: Incident) => OPEN.includes(i.status);

/** Waiting on a human verdict — the queue an operator works down. */
export const needsVerification = (i: Incident) => i.status === "PENDING_VERIFICATION";

/**
 * FR-M06-02b. A CRITICAL incident is created already `VERIFIED` and dispatched,
 * with human review *after* — so while `auto_verified` holds, the surface must
 * offer a **Recall** action. Without it, BDR-008's "reversible in one action"
 * is a claim with no button behind it.
 */
export const canRecall = (i: Incident) => Boolean(i.auto_verified) && i.status === "DISPATCHED";

/**
 * Auto-verified, but **not yet dispatched** — so there is nothing to recall.
 *
 * The state machine has twelve edges and `VERIFIED → PENDING_VERIFICATION` is
 * not one of them: what BDR-008 makes reversible is the auto-*dispatch*
 * (`DISPATCHED → VERIFIED`), not the auto-verification. Offering a Recall
 * button here would post a transition the server answers with 409.
 *
 * Today every auto-verified incident sits in exactly this state, because D33
 * has no duty roster and the CRITICAL fast path stops short of dispatch. The
 * operator still needs to know a guard was never sent — which is what this
 * distinguishes.
 */
export const isAwaitingDispatch = (i: Incident) => Boolean(i.auto_verified) && i.status === "VERIFIED";

/**
 * FR-M06-14. Replayed from a backlog after a partition. It must not be shown as
 * live: an alert about something that happened an hour ago, rendered as
 * happening now, sends a guard running at nothing.
 */
export const isStale = (i: Incident) => Boolean(i.is_stale);

/** FR-M06-04b. Escalation found nobody to assign. Nobody is coming, and the
 *  operator has to know that rather than assume dispatch is in hand. */
export const isUnassignable = (i: Incident) => Boolean(i.unassignable);

/**
 * BDR-003. An Intrusion from the zone rule engine is a **deterministic**
 * finding, not a model guess — and `confidence` is meaningless for it. The UI
 * must be able to say which, because "the model thinks 0.0" and "the rule
 * fired" look identical if you only read the class.
 */
export const isRuleRaised = (i: Incident) => i.source === "ZONE_RULE";

/** `confidence` only means something for a model detection. */
export const hasMeaningfulConfidence = (i: Incident) => i.source === "MODEL";

// ─── Labels ───────────────────────────────────────────────────────────────

export const crimeLabel = (c: string) => c.replace(/_/g, " ");

export const statusLabel = (s: IncidentStatus) => s.replace(/_/g, " ").toLowerCase();

const SOURCE_LABEL: Record<string, string> = {
  MODEL: "AI detection",
  ZONE_RULE: "Zone rule",
  PANIC: "Panic button",
  SYSTEM: "System",
};

export const sourceLabel = (s: string) => SOURCE_LABEL[s] ?? s;

export const formatRelative = (iso: string) => {
  const diff = Math.floor((Date.now() - new Date(iso).getTime()) / 1000);
  if (diff < 60) return `${diff}s ago`;
  if (diff < 3600) return `${Math.floor(diff / 60)} min ago`;
  return `${Math.floor(diff / 3600)}h ago`;
};

export const formatTime = (iso: string) => new Date(iso).toLocaleTimeString("en-GB", { hour12: false });

// ─── Cameras ──────────────────────────────────────────────────────────────

/**
 * The site map is an 800×450 SVG. Real deployments are a few hundred metres
 * across, so the projection is a plain linear fit over the bounding box of the
 * cameras actually present — not a map projection, and not pretending to be
 * one. It keeps relative positions honest, which is all a site plan needs.
 */
const MAP_W = 800;
const MAP_H = 450;
const MAP_PAD = 60;

export interface CameraView extends Camera {
  /** Position on the site-map SVG, projected from real coordinates. */
  mapX: number;
  mapY: number;
  /** How many open incidents this camera currently has. */
  openIncidents: number;
}

export function toCameraViews(
  cameras: readonly Camera[] | undefined,
  incidents: readonly Incident[] | undefined,
): CameraView[] {
  const list = cameras ?? [];
  if (list.length === 0) return [];

  const lats = list.map((c) => c.gps_lat);
  const lngs = list.map((c) => c.gps_lng);
  const [minLat, maxLat] = [Math.min(...lats), Math.max(...lats)];
  const [minLng, maxLng] = [Math.min(...lngs), Math.max(...lngs)];

  // A single camera, or several sharing a coordinate, would divide by zero.
  const spanLng = maxLng - minLng || 1;
  const spanLat = maxLat - minLat || 1;

  const open = incidents?.filter(isOpen) ?? [];

  return list.map((camera) => ({
    ...camera,
    mapX: MAP_PAD + ((camera.gps_lng - minLng) / spanLng) * (MAP_W - MAP_PAD * 2),
    // Latitude increases northward; SVG y increases downward.
    mapY: MAP_PAD + ((maxLat - camera.gps_lat) / spanLat) * (MAP_H - MAP_PAD * 2),
    openIncidents: open.filter((i) => i.camera_id === camera.camera_id).length,
  }));
}

/**
 * Frame rate and drop percentage are **not available**.
 *
 * The old fixture carried `fps: 24, droppedPct: 0.4` per camera, which read as
 * measurement and was decoration. M02 produces real stream health in Phase 3;
 * until then a surface that wants these should show that it does not have them
 * rather than a plausible number.
 */
export const STREAM_METRICS_AVAILABLE = false;
