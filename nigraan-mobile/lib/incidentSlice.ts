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

// Valid transitions a FIELD_GUARD may initiate (guard-facing subset of the FSM)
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

export function nextGuardStatus(
  current: IncidentStatus,
): IncidentStatus | null {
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
    applyOptimisticTransition(
      state,
      action: PayloadAction<{ id: string; status: IncidentStatus }>,
    ) {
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

export const {
  applyOptimisticTransition,
  clearOptimisticTransition,
  cacheIncidents,
  setSelectedIncident,
} = incidentSlice.actions;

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

export const selectCachedIncidents = (state: RootStateShape) =>
  state.incident.cachedIncidents;

export const selectSelectedIncidentId = (state: RootStateShape) =>
  state.incident.selectedIncidentId;
