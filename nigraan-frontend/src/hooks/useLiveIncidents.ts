import { useCallback, useEffect, useRef, useSyncExternalStore } from "react";

import {
  CAMERA_HEALTH_CHANGED,
  INCIDENT_CREATED,
  INCIDENT_ESCALATED,
  INCIDENT_STATUS_CHANGED,
  connectSocket,
  disconnectSocket,
  getSocket,
  type IncidentEventPayload,
} from "@/lib/socket";
import { authApi } from "@/store/api/authApi";
import { camerasApi } from "@/store/api/camerasApi";
import { incidentsApi } from "@/store/api/incidentsApi";
import { useAppDispatch, useAppSelector } from "@/store";

interface Options {
  /** Called when a new incident arrives, for the toast and the alert panel.
   *  Cache updates happen regardless of whether this is supplied. */
  onIncident?: (payload: IncidentEventPayload) => void;
  onEscalated?: (payload: IncidentEventPayload) => void;
}

/**
 * Keeps the incident cache live from M06's socket stream.
 *
 * **Socket events invalidate the RTK Query cache rather than feeding a parallel
 * state tree.** The component asks `useIncidentsQuery` for incidents and gets
 * fresh ones; there is no second copy of the queue to drift from the first.
 *
 * **And the client no longer computes priority.** The hook this replaces
 * carried a `PRIORITY_FLOOR` table mapping crime class to priority — a second
 * implementation of FR-M06-02 living in the browser, deriving from the class
 * alone while the Triage consumer derives from `(crime_class, confidence,
 * weapon_signal)` and applies the BDR-007 weapon bump. The two disagreed for
 * every weapon-corroborated detection, and the screen would have shown HIGH
 * where the database said CRITICAL. Priority is a server decision; the client
 * displays it.
 *
 * The payload is deliberately a subset of `Incident`, so this invalidates and
 * lets the REST layer supply the full row rather than patching the cache with
 * a partial that is missing half its fields.
 */
export function useLiveIncidents({ onIncident, onEscalated }: Options = {}) {
  const dispatch = useAppDispatch();
  const signedIn = useAppSelector((s) => s.auth.status === "signedIn");
  // When the last refused handshake was retried, so a refusal that persists
  // (a revoked session, an origin the server does not allow) cannot loop.
  const lastRetry = useRef(0);
  /**
   * Connection state read **from the socket**, not mirrored into React state.
   *
   * `useSyncExternalStore` is the React 19 answer for exactly this: the socket
   * already holds the truth, and copying it into `useState` from inside an
   * effect means a render where the two disagree. It also removes the
   * `set-state-in-effect` violation that pattern produces.
   */
  const subscribe = useCallback((notify: () => void) => {
    const s = getSocket();
    s.on("connect", notify);
    s.on("disconnect", notify);
    return () => {
      s.off("connect", notify);
      s.off("disconnect", notify);
    };
  }, []);
  const connected = useSyncExternalStore(
    subscribe,
    () => getSocket().connected,
    () => false,
  );

  // Held in refs so a caller passing an inline arrow does not tear the socket
  // down and rebuild it on every render. Written in an effect rather than
  // during render: React 19 treats a render-phase ref write as a side effect,
  // and under Strict Mode's double render it is one that runs twice.
  const onIncidentRef = useRef(onIncident);
  const onEscalatedRef = useRef(onEscalated);
  useEffect(() => {
    onIncidentRef.current = onIncident;
    onEscalatedRef.current = onEscalated;
  }, [onIncident, onEscalated]);

  useEffect(() => {
    if (!signedIn) {
      disconnectSocket();
      return;
    }

    const s = getSocket();
    connectSocket();

    // A refused handshake usually means the access cookie ran out while the
    // socket was down, and socket.io does not retry a refusal by itself. Renew
    // the session (which signs the page out if it cannot be renewed), then try
    // once more; at most every thirty seconds.
    const onConnectError = () => {
      const now = Date.now();
      if (now - lastRetry.current < 30_000) return;
      lastRetry.current = now;
      void dispatch(authApi.endpoints.currentSession.initiate(undefined, { forceRefetch: true }))
        .unwrap()
        .then(() => s.connect())
        .catch(() => undefined);
    };

    const onConnect = () => {
      // Anything that happened while the socket was down was missed: the
      // stream is not replayed to a reconnecting client. Refetching on connect
      // is what makes a dropped connection invisible rather than a silent gap
      // in the queue.
      dispatch(incidentsApi.util.invalidateTags([{ type: "Incident", id: "LIST" }]));
    };

    const handleCreated = (payload: IncidentEventPayload) => {
      dispatch(incidentsApi.util.invalidateTags([{ type: "Incident", id: "LIST" }]));
      onIncidentRef.current?.(payload);
    };

    const handleChanged = (payload: IncidentEventPayload) => {
      dispatch(
        incidentsApi.util.invalidateTags([
          { type: "Incident", id: payload.incident_id },
          { type: "Incident", id: "LIST" },
          { type: "IncidentEvents", id: payload.incident_id },
        ]),
      );
    };

    const handleEscalated = (payload: IncidentEventPayload) => {
      handleChanged(payload);
      onEscalatedRef.current?.(payload);
    };

    const handleCameraHealth = () => {
      dispatch(camerasApi.util.invalidateTags([{ type: "Camera", id: "LIST" }]));
    };

    s.on("connect", onConnect);
    s.on("connect_error", onConnectError);
    s.on(INCIDENT_CREATED, handleCreated);
    s.on(INCIDENT_STATUS_CHANGED, handleChanged);
    s.on(INCIDENT_ESCALATED, handleEscalated);
    s.on(CAMERA_HEALTH_CHANGED, handleCameraHealth);

    return () => {
      s.off("connect", onConnect);
      s.off("connect_error", onConnectError);
      s.off(INCIDENT_CREATED, handleCreated);
      s.off(INCIDENT_STATUS_CHANGED, handleChanged);
      s.off(INCIDENT_ESCALATED, handleEscalated);
      s.off(CAMERA_HEALTH_CHANGED, handleCameraHealth);
    };
  }, [signedIn, dispatch]);

  return { connected };
}
