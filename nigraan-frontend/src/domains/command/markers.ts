import L from "leaflet";

import type { Incident } from "@/types";

/**
 * What the command map draws (F3, scene 4; FR-M08-01, -02), rebuilt from the
 * legacy map's markers on the design tokens.
 *
 * **Colour is never the only difference** (FR-M08-01's "secondary shape or
 * icon encoding"): each open status has its own glyph as well as its colour,
 * so the map reads with the colour removed, as about one man in twelve sees it.
 * **One pin per camera, with a count** of every open incident there, counted
 * by the server (`GET /incidents/by-camera`): the legacy map's own measurement
 * found 94 incidents drawn as 94 markers on 8 positions, every one but the top
 * unreachable.
 */

type Status = Incident["status"];

const MARKS: Partial<Record<Status, { glyph: string; tone: string; label: string }>> = {
  PENDING_VERIFICATION: { glyph: "!", tone: "bg-sev-medium text-canvas", label: "Awaiting a decision" },
  VERIFIED: { glyph: "▲", tone: "bg-sev-high text-canvas", label: "Verified" },
  DISPATCHED: { glyph: "◆", tone: "bg-sev-critical text-sev-on-critical", label: "Guard dispatched" },
  ACKNOWLEDGED: { glyph: "●", tone: "bg-sev-critical text-sev-on-critical", label: "Guard on the way" },
  ON_SCENE: { glyph: "■", tone: "bg-ink text-canvas", label: "Guard on scene" },
};

/** The legend, in the order the work moves. */
export const LEGEND = Object.entries(MARKS).map(([status, mark]) => ({ status: status as Status, ...mark! }));

const ORDER: Status[] = ["DISPATCHED", "ACKNOWLEDGED", "ON_SCENE", "VERIFIED", "PENDING_VERIFICATION"];

/** The status a camera's pin shows: the one furthest along that still needs watching. */
export function pinStatus(present: Iterable<Status>): Status | null {
  const have = new Set(present);
  for (const status of ORDER) if (have.has(status)) return status;
  return null;
}

export function markLabel(status: Status): string {
  return MARKS[status]?.label ?? status;
}

function icon(html: string, size: number): L.DivIcon {
  return L.divIcon({ html, className: "", iconSize: [size, size], iconAnchor: [size / 2, size / 2] });
}

export function incidentIcon(status: Status, count: number, selected: boolean): L.DivIcon {
  const mark = MARKS[status] ?? MARKS.PENDING_VERIFICATION!;
  const badge =
    count > 1
      ? `<span class="absolute -right-2 -top-2 grid h-4 min-w-4 place-items-center rounded-full bg-canvas px-1 font-data text-[10px] text-ink ring-1 ring-line-strong">${count > 99 ? "99+" : count}</span>`
      : "";
  return icon(
    `<span class="relative grid size-7 place-items-center rounded-full ${mark.tone} text-label font-bold ring-2 ${selected ? "ring-focus" : "ring-canvas"}" aria-hidden="true">${mark.glyph}${badge}</span>`,
    28,
  );
}

/**
 * A camera with nothing open: a square, filled when it has an active zone.
 * Zones are drawn in the camera's own picture (frame coordinates), not on the
 * earth, so the map shows them as their camera's state and names them in its
 * tooltip; FR-M08-01's zone polygons wait on zones having a ground footprint.
 */
export function cameraIcon(offline: boolean, armed: boolean): L.DivIcon {
  const fill = offline ? "bg-ink-muted" : armed ? "bg-ink" : "bg-panel";
  return icon(
    `<span class="block size-4 rounded-tight ${fill} ring-2 ring-ink ring-offset-1 ring-offset-canvas" aria-hidden="true"></span>`,
    16,
  );
}

export function guardIcon(initials: string, fresh: boolean): L.DivIcon {
  return icon(
    `<span class="grid size-7 place-items-center rounded-full ${fresh ? "bg-cam-healthy" : "bg-ink-muted"} font-data text-[11px] font-semibold text-canvas ring-2 ring-canvas" aria-hidden="true">${initials}</span>`,
    28,
  );
}
