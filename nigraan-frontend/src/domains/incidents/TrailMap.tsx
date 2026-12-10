import "leaflet/dist/leaflet.css";

import L from "leaflet";
import { useEffect, useMemo } from "react";
import { MapContainer, Marker, Polyline, Tooltip, useMap } from "react-leaflet";

import { Basemap } from "@/domains/command/EstateMap";
import type { Camera } from "@/types";

/**
 * The route on the estate map: a line through the cameras in the order the
 * person was seen, each stop numbered. Only cameras with a known position.
 */
function Fit({ points }: { points: [number, number][] }) {
  const map = useMap();
  useEffect(() => {
    if (points.length === 1) map.setView(points[0], 17);
    else if (points.length > 1) map.fitBounds(L.latLngBounds(points), { padding: [28, 28], maxZoom: 17 });
  }, [map, points]);
  return null;
}

const numbered = (n: number, first: boolean) =>
  L.divIcon({
    className: "",
    iconSize: [24, 24],
    iconAnchor: [12, 12],
    html: `<span style="display:grid;place-items:center;width:24px;height:24px;border-radius:9999px;font:600 12px/1 system-ui;color:rgb(var(--n-on-action, 255 255 255));background:${
      first ? "rgb(var(--n-sev-critical))" : "rgb(var(--n-action))"
    };box-shadow:0 0 0 2px rgb(var(--n-canvas))">${n}</span>`,
  });

export function TrailMap({
  stops,
  cameras,
}: {
  stops: { camera_id: string; first_seen: string }[];
  cameras: Camera[];
}) {
  const placed = useMemo(
    () =>
      stops
        .map((s) => ({ stop: s, camera: cameras.find((c) => c.camera_id === s.camera_id) }))
        .filter((p): p is { stop: (typeof stops)[number]; camera: Camera } => !!p.camera),
    [stops, cameras],
  );
  const points = useMemo(
    () => placed.map((p) => [p.camera.gps_lat, p.camera.gps_lng] as [number, number]),
    [placed],
  );
  if (points.length === 0) return null;
  return (
    <div
      role="region"
      aria-label="The route on the map"
      className="h-64 overflow-hidden rounded-soft ring-1 ring-inset ring-line"
    >
      <MapContainer center={points[0]} zoom={16} maxZoom={19} minZoom={12} className="h-full w-full bg-panel">
        <Basemap />
        <Fit points={points} />
        <Polyline
          positions={points}
          pathOptions={{ className: "stroke-action", weight: 4, opacity: 0.9, dashArray: "6 6" }}
        />
        {placed.map((p, n) => (
          <Marker
            key={`${p.stop.camera_id}-${p.stop.first_seen}`}
            position={points[n]}
            icon={numbered(n + 1, n === 0)}
          >
            <Tooltip direction="top" offset={[0, -12]}>
              {n + 1}. {p.camera.name}
            </Tooltip>
          </Marker>
        ))}
      </MapContainer>
    </div>
  );
}
