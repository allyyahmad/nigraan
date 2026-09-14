import { useMemo } from "react";
import { CircleMarker, MapContainer, Marker, Popup, TileLayer, Tooltip, useMap } from "react-leaflet";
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
  /** FR-M08-07's toggle. The density is drawn from `history`, not from the
   *  live pins: "historical incident density" is a different question from
   *  "what is happening now", and answering it with the live set would make
   *  the heatmap brightest wherever nobody has responded yet. */
  heatmap?: boolean;
  history?: Incident[];
}

/** Islamabad, used only when there is nothing at all to fit. */
const FALLBACK_CENTRE: [number, number] = [33.6844, 73.0479];

/** Which incident a camera's pin speaks for: the one somebody most needs to act
 *  on. `VERIFIED` is waiting for a dispatch nobody has made; a dispatched one
 *  already has somebody walking towards it. */
const URGENCY: Record<string, number> = {
  VERIFIED: 0,
  PENDING_VERIFICATION: 1,
  DETECTED: 2,
  DISPATCHED: 3,
  ACKNOWLEDGED: 4,
  ON_SCENE: 5,
};

function compareUrgency(a: Incident, b: Incident): number {
  const byStatus = (URGENCY[a.status] ?? 9) - (URGENCY[b.status] ?? 9);
  if (byStatus !== 0) return byStatus;
  // Then newest first — an operator scanning a busy camera wants what just
  // happened, not what has been sitting there.
  return (b.detection_time ?? "").localeCompare(a.detection_time ?? "");
}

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
  heatmap = false,
  history = [],
}: Props) {
  const cameraById = useMemo(() => new Map(cameras.map((c) => [c.camera_id, c])), [cameras]);

  // **One pin per camera.** Incidents at a camera share its coordinate exactly,
  // so drawing one marker each stacks them: measured in a browser, 94 incidents
  // produced 94 markers at **8 positions**, and every camera marker underneath
  // was completely covered. The operator saw eight things and there were
  // ninety-four.
  const byCamera = useMemo(() => {
    const groups = new Map<string, Incident[]>();
    for (const incident of incidents) {
      const list = groups.get(incident.camera_id);
      if (list) list.push(incident);
      else groups.set(incident.camera_id, [incident]);
    }
    for (const list of groups.values()) list.sort(compareUrgency);
    return groups;
  }, [incidents]);

  // FR-M08-07. Counted once per render rather than per circle, and `busiest`
  // normalises the opacity so a quiet estate is not uniformly pale and a busy
  // one not uniformly red.
  const densityByCamera = useMemo(() => {
    const counts = new Map<string, number>();
    for (const incident of history) {
      counts.set(incident.camera_id, (counts.get(incident.camera_id) ?? 0) + 1);
    }
    return counts;
  }, [history]);
  const busiest = useMemo(() => Math.max(1, ...densityByCamera.values()), [densityByCamera]);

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

      {/* FR-M08-07's density overlay. Circles rather than a raster heat layer:
          `leaflet.heat` is another dependency to render eight points, and a
          blurred gradient over a few hundred metres of estate reads as a smear
          rather than as a count. Radius grows with the square root of the
          count so a camera with four times the incidents draws twice as wide —
          area, which is what the eye actually compares, stays proportional. */}
      {heatmap &&
        [...densityByCamera.entries()].map(([cameraId, count]) => {
          const camera = cameraById.get(cameraId);
          if (!camera) return null;
          return (
            <CircleMarker
              key={`heat-${cameraId}`}
              center={[camera.gps_lat, camera.gps_lng]}
              radius={12 + Math.sqrt(count) * 6}
              pathOptions={{
                color: "transparent",
                fillColor: "#ef4444",
                fillOpacity: Math.min(0.5, 0.12 + count / (busiest * 2.5)),
              }}
              interactive={false}
            >
              <Tooltip direction="top">
                {count} historical {count === 1 ? "incident" : "incidents"} · {camera.name}
              </Tooltip>
            </CircleMarker>
          );
        })}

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

      {[...byCamera.entries()].map(([cameraId, group]) => {
        const camera = cameraById.get(cameraId);
        if (!camera) return null;
        const lead = group[0];
        const mark = statusMark(lead.status);
        const selected = group.some((i) => i.incident_id === selectedIncidentId);
        return (
          <Marker
            key={cameraId}
            // Same coordinate as its camera; the pin is lifted clear of it in
            // *pixels* by its icon anchor, which is the only offset that holds
            // at every zoom. See `markers.ts` — a coordinate nudge was tried
            // and measured at four pixels.
            position={[camera.gps_lat, camera.gps_lng]}
            icon={incidentIcon(lead.status, group.length)}
            zIndexOffset={selected ? 2000 : 1000}
            eventHandlers={{ click: () => onSelectIncident?.(lead) }}
          >
            <Tooltip direction="top" offset={[0, -14]}>
              {group.length > 1
                ? `${group.length} incidents · most urgent: ${lead.crime_class}, ${mark.label}`
                : `${lead.crime_class} · ${mark.label}`}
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
