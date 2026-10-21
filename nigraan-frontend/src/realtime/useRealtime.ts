import { useCallback, useEffect, useRef, useSyncExternalStore } from "react";

import { authApi } from "@/domains/auth/api";
import { useAppDispatch, useAppSelector } from "@/store";
import { baseApi } from "@/store/baseApi";

import {
  CAMERA_HEALTH_CHANGED,
  INCIDENT_CREATED,
  INCIDENT_ESCALATED,
  INCIDENT_STATUS_CHANGED,
  SYSTEM_UPLINK,
  connectSocket,
  disconnectSocket,
  getSocket,
  type IncidentEventPayload,
} from "./socket";

/**
 * The one realtime service (FRONTEND_PLAN.md F1: FR-M06-07, FR-M01-08/13/14,
 * NFR-SEC-5).
 *
 * Until F1 the socket's whole life was managed inside the operator console's
 * own hook, so no other screen was live and every new screen would have had to
 * manage a connection again. Now the app shell mounts `useRealtimeConnection`
 * once, and it owns the connection:
 *
 * - **connected while signed in**, on the session cookie (the handshake is
 *   authenticated and room-scoped by the server);
 * - **recovered when refused or dropped**: the server closes a socket whose
 *   token has expired (the five-minute re-authorisation sweep, FR-M01-14) or
 *   whose session was revoked (FR-M01-13), and socket.io does not reconnect on
 *   its own after either. The session is renewed and the socket reconnected,
 *   or, if the session is gone, the page signs out;
 * - **the cache kept honest for every screen**: each event invalidates exactly
 *   the queries it changes, and a (re)connect refetches what the gap may have
 *   hidden, since the stream is not replayed to a reconnecting client.
 *
 * Screens add only their own reactions, a sound or a pop-up, with
 * `useRealtimeEvent`, and read the connection with `useRealtimeStatus`.
 */

/** At most one session renewal and reconnect per this many milliseconds. */
const RECOVERY_INTERVAL_MS = 30_000;

export function useRealtimeConnection(): void {
  const dispatch = useAppDispatch();
  const signedIn = useAppSelector((s) => s.auth.status === "signedIn");
  const lastRecovery = useRef(0);

  useEffect(() => {
    if (!signedIn) {
      disconnectSocket();
      return;
    }

    const s = getSocket();
    connectSocket();

    const invalidate = (...tags: Parameters<typeof baseApi.util.invalidateTags>[0]) =>
      dispatch(baseApi.util.invalidateTags(tags));

    const onConnect = () =>
      invalidate({ type: "Incident", id: "LIST" }, { type: "Camera", id: "LIST" }, "System");

    // A refusal or a server-side close usually means the access cookie ran
    // out; renewing the session either fixes it or signs the page out. Throttled,
    // so a refusal that persists (an origin the server does not allow) cannot loop.
    const recover = () => {
      const now = Date.now();
      if (now - lastRecovery.current < RECOVERY_INTERVAL_MS) return;
      lastRecovery.current = now;
      void dispatch(authApi.endpoints.currentSession.initiate(undefined, { forceRefetch: true }))
        .unwrap()
        .then(() => s.connect())
        .catch(() => undefined);
    };
    const onDisconnect = (reason: string) => {
      if (reason === "io server disconnect") recover();
    };

    const onCreated = () => invalidate({ type: "Incident", id: "LIST" });
    const onChanged = (payload: IncidentEventPayload) =>
      invalidate(
        { type: "Incident", id: payload.incident_id },
        { type: "Incident", id: "LIST" },
        { type: "IncidentEvents", id: payload.incident_id },
      );
    const onCameraHealth = () => invalidate({ type: "Camera", id: "LIST" });
    const onUplink = () => invalidate("System");

    s.on("connect", onConnect);
    s.on("connect_error", recover);
    s.on("disconnect", onDisconnect);
    s.on(INCIDENT_CREATED, onCreated);
    s.on(INCIDENT_STATUS_CHANGED, onChanged);
    s.on(INCIDENT_ESCALATED, onChanged);
    s.on(CAMERA_HEALTH_CHANGED, onCameraHealth);
    s.on(SYSTEM_UPLINK, onUplink);

    return () => {
      s.off("connect", onConnect);
      s.off("connect_error", recover);
      s.off("disconnect", onDisconnect);
      s.off(INCIDENT_CREATED, onCreated);
      s.off(INCIDENT_STATUS_CHANGED, onChanged);
      s.off(INCIDENT_ESCALATED, onChanged);
      s.off(CAMERA_HEALTH_CHANGED, onCameraHealth);
      s.off(SYSTEM_UPLINK, onUplink);
    };
  }, [signedIn, dispatch]);
}

/**
 * Whether the socket is connected, read from the socket itself rather than
 * mirrored into React state, which would allow a render where the two disagree.
 */
export function useRealtimeStatus(): { connected: boolean } {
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
  return { connected };
}

/**
 * React to one realtime event. The handler is held in a ref, so a caller
 * passing an inline arrow does not resubscribe on every render; the cache
 * invalidation for the event already happens in the service.
 */
export function useRealtimeEvent<T>(event: string, handler: ((payload: T) => void) | undefined): void {
  const ref = useRef(handler);
  useEffect(() => {
    ref.current = handler;
  }, [handler]);

  useEffect(() => {
    const s = getSocket();
    const listener = (payload: T) => ref.current?.(payload);
    s.on(event, listener);
    return () => {
      s.off(event, listener);
    };
  }, [event]);
}
