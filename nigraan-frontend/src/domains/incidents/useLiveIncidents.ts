import { INCIDENT_CREATED, INCIDENT_ESCALATED, type IncidentEventPayload } from "@/realtime/socket";
import { useRealtimeEvent, useRealtimeStatus } from "@/realtime/useRealtime";

interface Options {
  /** Called when a new incident arrives, for the toast and the alert panel. */
  onIncident?: (payload: IncidentEventPayload) => void;
  onEscalated?: (payload: IncidentEventPayload) => void;
}

/**
 * A screen's view of M06's incident stream: its own reactions to new and
 * escalated incidents, and whether the stream is connected.
 *
 * **The connection and the cache are the realtime service's**
 * (`src/realtime/useRealtime.ts`), mounted once by the app shell. Socket events
 * invalidate the RTK Query cache rather than feeding a parallel state tree: a
 * screen asks `useIncidentsQuery` for incidents and gets fresh ones, and there
 * is no second copy of the queue to drift from the first.
 *
 * **And the client does not compute priority.** An earlier hook carried a
 * `PRIORITY_FLOOR` table mapping crime class to priority, a second
 * implementation of FR-M06-02 that disagreed with the Triage consumer for every
 * weapon-corroborated detection. Priority is a server decision; the client
 * displays it.
 */
export function useLiveIncidents({ onIncident, onEscalated }: Options = {}) {
  useRealtimeEvent(INCIDENT_CREATED, onIncident);
  useRealtimeEvent(INCIDENT_ESCALATED, onEscalated);
  return useRealtimeStatus();
}
