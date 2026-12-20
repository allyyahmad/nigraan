import "leaflet/dist/leaflet.css";

import L from "leaflet";
import { leafletLayer } from "protomaps-leaflet";
import { useEffect, useMemo, useRef, useState } from "react";
import { MapContainer, Marker, Tooltip, useMap } from "react-leaflet";

import type { GuardOnDuty } from "@/domains/guards/api";
import type { CameraOpenCount } from "@/domains/incidents/api";
import type { Camera, Incident, Zone } from "@/types";

import { cameraIcon, guardIcon, incidentIcon, markLabel, pinStatus } from "./markers";

/**
 * The estate map (F3, scene 4; FR-M08-01 to -03): the estate's own vector
 * tiles, served by the console (`public/tiles/estate`, from
 * `scripts/fetch-estate-tiles.mjs`), so it draws with the internet link down
 * and no outside tile server learns where the estate is. Cameras; one pin per
 * camera with open incidents, its status in glyph and colour and a count; the
 * guards on duty at their last position, refreshed every 30 seconds by the
 * caller, greyed when that position is old.
 */

const TILES = "/tiles/estate/{z}/{x}/{y}.mvt";

function useThemeFlavor(): "light" | "dark" {
  const read = (): "light" | "dark" =>
    document.documentElement.dataset.theme === "light" ? "light" : "dark";
  const [flavor, setFlavor] = useState(read);
  useEffect(() => {
    const watch = new MutationObserver(() => setFlavor(read()));
    watch.observe(document.documentElement, { attributes: true, attributeFilter: ["data-theme"] });
    return () => watch.disconnect();
  }, []);
  return flavor;
}

/** The estate's own vector tiles, following the console's theme. */
export function Basemap() {
  const map = useMap();
  const flavor = useThemeFlavor();
  useEffect(() => {
    const layer = leafletLayer({
      url: TILES,
      flavor,
      lang: "en",
      maxDataZoom: 15,
      attribution: "© OpenStreetMap contributors · Protomaps",
    }) as unknown as L.Layer;
    layer.addTo(map);
    return () => {
      layer.remove();
    };
  }, [map, flavor]);
  return null;
}

function FlyTo({ to }: { to: [number, number] | null }) {
  const map = useMap();
  useEffect(() => {
    if (!to) return;
    const zoom = Math.max(map.getZoom(), 17);
    // Leaflet animates in script, out of the stylesheet's reach.
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) map.setView(to, zoom);
    else map.flyTo(to, zoom, { duration: 0.5 });
  }, [map, to]);
  return null;
}

/**
 * Centre on the estate once its cameras are known. `MapContainer` reads `center`
 * only when it mounts, so a map drawn before the camera list arrived stayed on
 * the default spot, kilometres from every pin.
 */
function CentreOnce({ points }: { points: [number, number][] }) {
  const map = useMap();
  const done = useRef(false);
  useEffect(() => {
    if (points.length === 0 || done.current) return;
    // Every camera in view: the estate, not the average point between its cameras.
    if (points.length === 1) map.setView(points[0], 17);
    else map.fitBounds(L.latLngBounds(points), { padding: [40, 40], maxZoom: 17 });
    done.current = true;
  }, [map, points]);
  return null;
}

interface Props {
  cameras: Camera[];
  counts: CameraOpenCount[];
  guards: GuardOnDuty[];
  zones: Zone[];
  selectedCamera: string | null;
  onCamera: (cameraId: string) => void;
  /** Drawn over the map, under the pins: the heatmap (FR-M08-07). */
  overlay?: React.ReactNode;
}

function initials(name: string): string {
  return name
    .split(/\s+/)
    .map((w) => w[0])
    .join("")
    .slice(0, 2)
    .toUpperCase();
}

export function EstateMap({ cameras, counts, guards, zones, selectedCamera, onCamera, overlay }: Props) {
  const centre = useMemo<[number, number]>(() => {
    if (cameras.length === 0) return [33.6844, 73.0479];
    const lat = cameras.reduce((n, c) => n + c.gps_lat, 0) / cameras.length;
    const lng = cameras.reduce((n, c) => n + c.gps_lng, 0) / cameras.length;
    return [lat, lng];
  }, [cameras]);
  const byCamera = useMemo(() => {
    const m = new Map<string, { statuses: Incident["status"][]; total: number }>();
    for (const row of counts) {
      const entry = m.get(row.camera_id) ?? { statuses: [], total: 0 };
      entry.statuses.push(row.status);
      entry.total += row.count;
      m.set(row.camera_id, entry);
    }
    return m;
  }, [counts]);
  const zonesOf = useMemo(() => {
    const m = new Map<string, string[]>();
    for (const z of zones)
      if (z.is_active && z.camera_id) m.set(z.camera_id, [...(m.get(z.camera_id) ?? []), z.name]);
    return m;
  }, [zones]);
  const selected = cameras.find((c) => c.camera_id === selectedCamera);
  const cameraPoints = useMemo(
    () => cameras.map((c) => [c.gps_lat, c.gps_lng] as [number, number]),
    [cameras],
  );

  return (
    <div role="region" aria-label="Estate map" className="h-full w-full">
      <MapContainer
        center={centre}
        zoom={17}
        maxZoom={19}
        minZoom={13}
        className="h-full w-full bg-panel"
        attributionControl
      >
        <Basemap />
        {overlay}
        <CentreOnce points={cameraPoints} />
        <FlyTo to={selected ? [selected.gps_lat, selected.gps_lng] : null} />
        {cameras.map((c) => {
          const here = byCamera.get(c.camera_id) ?? { statuses: [], total: 0 };
          const status = pinStatus(here.statuses);
          const zoneNames = zonesOf.get(c.camera_id) ?? [];
          const zoneLine = zoneNames.length ? `Zones: ${zoneNames.join(", ")}` : "No zones";
          // Keyed by what the marker says: Leaflet reads a marker's title only
          // when it creates it, so a camera that gained an incident kept "no open
          // incidents" as its name for a screen reader while its icon changed.
          return status ? (
            <Marker
              key={`${c.camera_id}:${status}:${here.total}:${zoneLine}`}
              position={[c.gps_lat, c.gps_lng]}
              icon={incidentIcon(status, here.total, c.camera_id === selectedCamera)}
              // Above a guard's badge: a guard standing at a camera must not
              // hide what is open there.
              zIndexOffset={1000}
              eventHandlers={{ click: () => onCamera(c.camera_id) }}
              keyboard
              title={`${c.name}: ${here.total} open, ${markLabel(status).toLowerCase()}`}
            >
              <Tooltip direction="top" offset={[0, -14]}>
                <span className="block font-medium">
                  {c.name}: {here.total} open · {markLabel(status)}
                </span>
                {zoneLine}
              </Tooltip>
            </Marker>
          ) : (
            <Marker
              key={`${c.camera_id}:none:${c.status}:${zoneLine}`}
              position={[c.gps_lat, c.gps_lng]}
              icon={cameraIcon(c.status === "OFFLINE", zoneNames.length > 0)}
              eventHandlers={{ click: () => onCamera(c.camera_id) }}
              keyboard
              title={`${c.name}: no open incidents. ${zoneLine}`}
            >
              <Tooltip direction="top" offset={[0, -8]}>
                <span className="block font-medium">{c.name}</span>
                {c.status === "OFFLINE" ? "Offline · " : ""}
                {zoneLine}
              </Tooltip>
            </Marker>
          );
        })}
        {guards
          .filter((g) => g.lat !== null && g.lat !== undefined && g.lng !== null && g.lng !== undefined)
          .map((g) => (
            <Marker
              key={g.user_id}
              position={[g.lat!, g.lng!]}
              icon={guardIcon(initials(g.full_name), g.position_fresh)}
              title={`${g.full_name}${g.badge_number ? ` (${g.badge_number})` : ""}, ${g.duty_status === "ON_SCENE" ? "on scene" : "on duty"}${g.position_fresh ? "" : ", position old"}`}
            >
              <Tooltip direction="top" offset={[0, -14]}>
                {g.full_name} · {g.duty_status === "ON_SCENE" ? "on scene" : "on duty"}
                {g.position_fresh ? "" : " · position old"}
              </Tooltip>
            </Marker>
          ))}
      </MapContainer>
    </div>
  );
}
