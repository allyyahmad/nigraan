import type { Camera, Incident } from "@/types";

/**
 * Map search — FR-M08-08, task 4.8.
 *
 * *"Map search by incident ID, location, or crime type."* Three different kinds
 * of thing behind one box, which is the whole difficulty: an operator typing
 * `gate` means a place, `fighting` means a class, and a pasted UUID means one
 * specific incident.
 *
 * **An id match short-circuits everything.** Somebody pasting an incident id has
 * one incident in mind and is usually reading it off another screen or a radio
 * call; returning it alongside nine fuzzy matches for the same hex digits would
 * bury the thing they asked for.
 *
 * **The prefix rule is deliberate.** Incident ids are long, and an operator
 * reading one over the radio gets through the first block before anyone has
 * finished writing it down — so an eight-character prefix matches, the way `git`
 * treats a short SHA.
 */

export interface SearchHit {
  incident: Incident;
  /** Why it matched, so the result list can say. */
  reason: "id" | "camera" | "class" | "priority";
  label: string;
}

function normalise(text: string): string {
  return text.trim().toLowerCase();
}

/** The shortest id fragment worth matching on. Below this almost anything
 *  matches and the result list stops being a result. */
const MIN_ID_PREFIX = 4;

export function search(query: string, incidents: Incident[], cameras: Camera[]): SearchHit[] {
  const needle = normalise(query);
  if (needle.length === 0) return [];

  const cameraById = new Map(cameras.map((c) => [c.camera_id, c]));
  const nameFor = (id: string) => cameraById.get(id)?.name ?? "unknown camera";

  // 1. An exact or prefix id match wins outright.
  if (needle.length >= MIN_ID_PREFIX) {
    const byId = incidents.filter((i) => i.incident_id.toLowerCase().startsWith(needle));
    if (byId.length > 0) {
      return byId.map((incident) => ({
        incident,
        reason: "id" as const,
        label: `${incident.crime_class} · ${nameFor(incident.camera_id)}`,
      }));
    }
  }

  const hits: SearchHit[] = [];
  const seen = new Set<string>();

  const push = (incident: Incident, reason: SearchHit["reason"], label: string) => {
    if (seen.has(incident.incident_id)) return;
    seen.add(incident.incident_id);
    hits.push({ incident, reason, label });
  };

  // 2. Location: the camera's name. An operator says "gate", not a uuid.
  for (const incident of incidents) {
    const camera = cameraById.get(incident.camera_id);
    if (camera && normalise(camera.name).includes(needle)) {
      push(incident, "camera", `${incident.crime_class} · ${camera.name}`);
    }
  }

  // 3. Crime type.
  for (const incident of incidents) {
    if (normalise(incident.crime_class).includes(needle)) {
      push(incident, "class", `${incident.crime_class} · ${nameFor(incident.camera_id)}`);
    }
  }

  // 4. Priority. Not in FR-M08-08's list, and included because an operator
  // typing "critical" during an incident means something unambiguous and the
  // alternative is an empty result that looks like a broken search.
  for (const incident of incidents) {
    if (normalise(incident.priority).includes(needle)) {
      push(incident, "priority", `${incident.crime_class} · ${nameFor(incident.camera_id)}`);
    }
  }

  return hits;
}
