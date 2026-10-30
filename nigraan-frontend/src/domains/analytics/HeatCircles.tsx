import { CircleMarker, Tooltip } from "react-leaflet";

import type { Heatmap } from "./api";

/**
 * Verified incidents as circles at each camera, area by count (FR-M09-01,
 * FR-M08-07). Neutral ink, not a hue: on this console colour means priority,
 * health or selection, and density is none of those.
 */
export function HeatCircles({ points }: { points: Heatmap["points"] }) {
  const most = Math.max(1, ...points.map((p) => p.count));
  return (
    <>
      {points.map((p) => (
        <CircleMarker
          key={p.camera_id}
          center={[p.lat, p.lng]}
          radius={8 + 32 * Math.sqrt(p.count / most)}
          pathOptions={{ className: "nigraan-heat", fillOpacity: 1, opacity: 1, weight: 1.5 }}
        >
          <Tooltip direction="top">
            {p.name}: {p.count} verified
          </Tooltip>
        </CircleMarker>
      ))}
    </>
  );
}
