/**
 * Re-exported from `view.ts`, which is where the display layer now lives.
 *
 * Kept as a module so the components that import from `./utils` keep working;
 * the two functions that used to be here and are **gone** are
 * `priorityForConfidence` and `sortAlerts`. The first was a client-side
 * reimplementation of FR-M06-02 that disagreed with the server, and the second
 * sorted a fixture type that no longer exists.
 */
export { crimeLabel, formatRelative, formatTime, sortIncidents, sourceLabel, statusLabel } from "./view";
