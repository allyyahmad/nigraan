import { useMemo } from "react";
import { MapContainer, Marker, Popup, TileLayer, Tooltip, useMap } from "react-leaflet";
import "leaflet/dist/leaflet.css";

import type { GuardOnDuty } from "@/store/api/guardsApi";
import type { Camera, Incident } from "@/types";
import { cameraIcon, guardIcon, incidentIcon, statusMark } from "./markers";

/**
 * The estate, as a map — FR-M08-01, FR-M08-02.
 *
 * **Everything drawn here has a real coordinate behind it.** Cameras carry
 * `gps_lat`/`gps_lng`; incidents are placed at the camera that raised them;
 * guards are placed at their last GPS ping. Nothing is placed by guesswork, and
 * the one thing FR-M08-01 asks for that *cannot* be placed honestly — zone
 * polygons, which live in normalised camera-frame coordinates and have no
 * geographic meaning without camera pose — is drawn as a ring on the camera
 * that owns the zone instead of as a fabricated shape on the ground. Drift item
 * **D55** records the modelling decision that would let it be drawn properly.
 *
 * **The view fits the data rather than a hard-coded centre.** An estate is a
 * few hundred metres across and a wrong default centre puts every marker off
 * screen — which looks exactly like a map with no data on it.
 */

interface Props {
  cameras: Camera[];
  incidents: Incident[];
  guards: GuardOnDuty[];
  armedCameraIds: Set<string>;
  selectedIncidentId?: string | null;
  onSelectIncident?: (incident: Incident) => void;
}

/** Islamabad, used only when there is nothing at all to fit. */
const FALLBACK_CENTRE: [number, number] = [33.6844, 73.0479];

function FitToData({ points }: { points: [number, number][] }) {
  const map = useMap();
  useMemo(() => {
    if (points.length === 0) return;
    if (points.length === 1) {
      map.setView(points[0], 18);
      return;
    }
    map.fitBounds(points, { padding: [40, 40], maxZoom: 19 });
  }, [map, points]);
  return null;
}

export function CommandMap({
  cameras,
  incidents,
  guards,
  armedCameraIds,
  selectedIncidentId,
  onSelectIncident,
}: Props) {
  const cameraById = useMemo(() => new Map(cameras.map((c) => [c.camera_id, c])), [cameras]);

  const points = useMemo<[number, number][]>(() => {
    const out: [number, number][] = cameras.map((c) => [c.gps_lat, c.gps_lng]);
    for (const g of guards) {
      if (g.lat != null && g.lng != null) out.push([g.lat, g.lng]);
    }
    return out;
  }, [cameras, guards]);

  return (
    <MapContainer
      center={points[0] ?? FALLBACK_CENTRE}
      zoom={17}
      scrollWheelZoom
      className="h-full w-full rounded-md"
      // Leaflet's own attribution requirement — OSM tiles are used under ODbL
      // and the credit is a licence condition, not a courtesy.
      attributionControl
    >
      <TileLayer
        url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
        attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
        maxZoom={19}
      />
      <FitToData points={points} />

      {cameras.map((camera) => (
        <Marker
          key={camera.camera_id}
          position={[camera.gps_lat, camera.gps_lng]}
          icon={cameraIcon(camera.status === "HEALTHY", armedCameraIds.has(camera.camera_id))}
        >
          <Tooltip direction="top" offset={[0, -12]}>
            {camera.name}
            {armedCameraIds.has(camera.camera_id) ? " · armed zone" : ""}
          </Tooltip>
          <Popup>
            <div className="text-[12px]">
              <div className="font-semibold">{camera.name}</div>
              <div className="mt-1">Status: {camera.status}</div>
            </div>
          </Popup>
        </Marker>
      ))}

      {incidents.map((incident) => {
        const camera = cameraById.get(incident.camera_id);
        if (!camera) return null;
        const mark = statusMark(incident.status);
        return (
          <Marker
            key={incident.incident_id}
            position={[camera.gps_lat, camera.gps_lng]}
            icon={incidentIcon(incident.status)}
            // Incidents sit above cameras: an incident hidden behind the
            // camera that raised it is the one marker that must not be missed.
            zIndexOffset={selectedIncidentId === incident.incident_id ? 2000 : 1000}
            eventHandlers={{ click: () => onSelectIncident?.(incident) }}
          >
            <Tooltip direction="top" offset={[0, -14]}>
              {incident.crime_class} · {mark.label}
            </Tooltip>
          </Marker>
        );
      })}

      {guards.map((guard) =>
        guard.lat == null || guard.lng == null ? null : (
          <Marker
            key={guard.user_id}
            position={[guard.lat, guard.lng]}
            icon={guardIcon(guard.duty_status === "ON_SCENE", guard.position_fresh)}
            zIndexOffset={1500}
          >
            <Tooltip direction="top" offset={[0, -12]}>
              {guard.full_name}
              {guard.position_fresh
                ? ""
                : ` · last seen ${Math.round((guard.position_age_seconds ?? 0) / 60)} min ago`}
            </Tooltip>
          </Marker>
        ),
      )}
    </MapContainer>
  );
}
