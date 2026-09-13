import L from "leaflet";

import type { IncidentStatus } from "@/types";

/**
 * What the map draws, and why each thing looks the way it does — FR-M08-01.
 *
 * **Colour is never the only difference.** FR-M08-01 asks for incident pins
 * "colour-coded by status **with a secondary shape or icon encoding**", and the
 * reason is not decoration: roughly one man in twelve has some form of
 * red-green colour blindness, and this is a night-shift surface where the
 * difference between a verified incident and a dismissed one decides whether
 * anybody is dispatched. Every status here differs in glyph *and* in colour, so
 * the map is readable with the colour removed entirely.
 *
 * The markers are divIcons rather than image sprites so the same CSS custom
 * properties that theme the rest of the dashboard reach them, and so a status
 * change re-renders without fetching anything.
 */

/** Glyph, colour and a spoken label for every incident status. */
const STATUS_MARKS: Record<string, { glyph: string; colour: string; label: string }> = {
  DETECTED: { glyph: "?", colour: "#94a3b8", label: "Detected" },
  PENDING_VERIFICATION: { glyph: "!", colour: "#f59e0b", label: "Awaiting verification" },
  VERIFIED: { glyph: "▲", colour: "#ef4444", label: "Verified" },
  DISPATCHED: { glyph: "◆", colour: "#8b5cf6", label: "Dispatched" },
  ACKNOWLEDGED: { glyph: "●", colour: "#6366f1", label: "Acknowledged" },
  ON_SCENE: { glyph: "■", colour: "#0ea5e9", label: "Guard on scene" },
  RESOLVED: { glyph: "✓", colour: "#10b981", label: "Resolved" },
  DISMISSED: { glyph: "✕", colour: "#64748b", label: "Dismissed" },
};

const FALLBACK = { glyph: "?", colour: "#94a3b8", label: "Unknown" };

export function statusMark(status: IncidentStatus | string) {
  return STATUS_MARKS[status] ?? FALLBACK;
}

/** Every status the map can draw, for the legend. */
export const LEGEND = Object.entries(STATUS_MARKS).map(([status, mark]) => ({ status, ...mark }));

function divIcon(html: string, className: string, size: number): L.DivIcon {
  return L.divIcon({
    html,
    className,
    iconSize: [size, size],
    iconAnchor: [size / 2, size / 2],
  });
}

export function incidentIcon(status: IncidentStatus | string): L.DivIcon {
  const { glyph, colour, label } = statusMark(status);
  return divIcon(
    `<span role="img" aria-label="${label}" style="
       display:flex;align-items:center;justify-content:center;
       width:26px;height:26px;border-radius:50%;
       background:${colour};color:#fff;font-size:13px;font-weight:700;
       border:2px solid rgba(255,255,255,.9);box-shadow:0 1px 4px rgba(0,0,0,.4);
     ">${glyph}</span>`,
    "nigraan-pin",
    26,
  );
}

export function cameraIcon(healthy: boolean, armed: boolean): L.DivIcon {
  // A camera that is *armed* carries a ring. This is the honest stand-in for
  // FR-M08-01's "zone polygons": zones are stored in normalised **frame**
  // coordinates and cannot be projected onto the earth without camera pose,
  // which nothing models — see drift item D55. Showing which cameras have an
  // armed zone is true; drawing a polygon on the map would not be.
  const colour = healthy ? "#334155" : "#ef4444";
  return divIcon(
    `<span role="img" aria-label="Camera, ${healthy ? "healthy" : "offline"}${
      armed ? ", armed zone" : ""
    }" style="
       display:flex;align-items:center;justify-content:center;
       width:22px;height:22px;border-radius:4px;
       background:${colour};color:#fff;font-size:11px;
       border:2px solid ${armed ? "#f59e0b" : "rgba(255,255,255,.85)"};
     ">▣</span>`,
    "nigraan-camera",
    22,
  );
}

export function guardIcon(onScene: boolean, fresh: boolean): L.DivIcon {
  // **A stale fix is drawn differently, deliberately.** The backend refuses to
  // rank a guard by distance from an old ping; a badge that looks confident
  // anyway is how somebody gets sent to the wrong gate. Dashed border and
  // reduced opacity say "this is where they were", not "this is where they are".
  const colour = onScene ? "#0ea5e9" : "#10b981";
  return divIcon(
    `<span role="img" aria-label="Guard${onScene ? " on scene" : " on duty"}${
      fresh ? "" : ", position may be out of date"
    }" style="
       display:flex;align-items:center;justify-content:center;
       width:24px;height:24px;border-radius:50%;
       background:${colour};color:#fff;font-size:11px;font-weight:700;
       opacity:${fresh ? 1 : 0.55};
       border:2px ${fresh ? "solid" : "dashed"} rgba(255,255,255,.9);
     ">\u{1F6E1}</span>`,
    "nigraan-guard",
    24,
  );
}
