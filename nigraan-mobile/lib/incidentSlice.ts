/**
 * Incident slice — runtime cache of incidents dispatched to this guard.
 *
 * RTK Query (lib/api.ts) owns fetching; this slice holds transient UI state
 * such as locally-applied optimistic status updates and the selected incident.
 *
 * State machine enforced here matches FR-M06-02:
 *   DETECTED → PENDING_VERIFICATION → VERIFIED → DISPATCHED
 *     → ACKNOWLEDGED → ON_SCENE → RESOLVED
 *   PENDING_VERIFICATION → DISMISSED (exit branch)
 */

import { createSlice, PayloadAction } from '@reduxjs/toolkit';
import type { Incident, IncidentStatus } from '../types';

/**
 * The guard's *forward* move from each status.
 *
 * **This is a second copy of a rule the server owns, and it survives for one
 * reason: FR-M11-08 makes this app offline-first.** A guard in a basement must
 * still see the right button, and there is nobody to ask. When the server is
 * reachable it sends `allowed_transitions` on each incident
 * (`GET /guards/me/incidents`, computed from `state_machine.TRANSITIONS`) and
 * that wins — see `nextGuardStatus`.
 *
 * **It had already drifted.** The previous table offered
 * `DISPATCHED → ACKNOWLEDGED` and nothing else from `DISPATCHED`, silently
 * omitting `DISPATCHED → VERIFIED` — FR-M06-17's decline path. A guard who
 * could not attend had no way to say so, because a duplicated rule had lost
 * one. `declineTarget` restores it.
 */
export const GUARD_TRANSITIONS: Record<IncidentStatus, IncidentStatus | null> = {
  DETECTED: null,
  PENDING_VERIFICATION: null,
  VERIFIED: null,
  DISPATCHED: 'ACKNOWLEDGED',
  ACKNOWLEDGED: 'ON_SCENE',
  ON_SCENE: 'RESOLVED',
  RESOLVED: null,
  DISMISSED: null,
};

/** FR-M06-17: the guard declines, and it returns to VERIFIED for reassignment
 *  rather than being dismissed — the incident is still real, only the
 *  assignment failed. */
export const DECLINE_TARGET: Partial<Record<IncidentStatus, IncidentStatus>> = {
  DISPATCHED: 'VERIFIED',
};

export function nextGuardStatus(
  current: IncidentStatus,
  allowedFromServer?: string[] | null,
): IncidentStatus | null {
  // The server's answer wins whenever we have one: it is computed from the
  // state machine itself and cannot drift from it.
  if (allowedFromServer && allowedFromServer.length > 0) {
    const forward = GUARD_TRANSITIONS[current];
    if (forward && allowedFromServer.includes(forward)) return forward;
    const others = allowedFromServer.filter((s) => s !== DECLINE_TARGET[current]);
    return (others[0] as IncidentStatus) ?? null;
  }
  return GUARD_TRANSITIONS[current] ?? null;
}

// ─── State ────────────────────────────────────────────────────────────────────
interface IncidentState {
  // Optimistic overrides keyed by incident_id — applied before server confirms
  optimisticStatuses: Record<string, IncidentStatus>;
  // Incidents we know about locally (populated from RTK Query results)
  cachedIncidents: Incident[];
  selectedIncidentId: string | null;
}

const initialState: IncidentState = {
  optimisticStatuses: {},
  cachedIncidents: [],
  selectedIncidentId: null,
};

// ─── Slice ────────────────────────────────────────────────────────────────────
const incidentSlice = createSlice({
  name: 'incident',
  initialState,
  reducers: {
    /** Apply an optimistic status update before the API call confirms. */
    applyOptimisticTransition(state, action: PayloadAction<{ id: string; status: IncidentStatus }>) {
      state.optimisticStatuses[action.payload.id] = action.payload.status;
    },

    /** Remove the optimistic override — call on API success or rollback on error. */
    clearOptimisticTransition(state, action: PayloadAction<string>) {
      delete state.optimisticStatuses[action.payload];
    },

    /** Cache incidents fetched from RTK Query for offline reading. */
    cacheIncidents(state, action: PayloadAction<Incident[]>) {
      state.cachedIncidents = action.payload;
    },

    setSelectedIncident(state, action: PayloadAction<string | null>) {
      state.selectedIncidentId = action.payload;
    },
  },
});

export const { applyOptimisticTransition, clearOptimisticTransition, cacheIncidents, setSelectedIncident } =
  incidentSlice.actions;

export default incidentSlice.reducer;

// ─── Selectors ────────────────────────────────────────────────────────────────

interface RootStateShape {
  incident: IncidentState;
}

/**
 * Returns the effective status for an incident — optimistic if pending,
 * otherwise the server value.
 */
export function selectEffectiveStatus(
  state: RootStateShape,
  incidentId: string,
  serverStatus: IncidentStatus,
): IncidentStatus {
  return state.incident.optimisticStatuses[incidentId] ?? serverStatus;
}

export const selectCachedIncidents = (state: RootStateShape) => state.incident.cachedIncidents;

export const selectSelectedIncidentId = (state: RootStateShape) => state.incident.selectedIncidentId;
