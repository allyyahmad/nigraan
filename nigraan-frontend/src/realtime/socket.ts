import { io, type Socket } from "socket.io-client";

/**
 * The Socket.IO client.
 *
 * **The browser presents the session cookie** (FR-M01-08, NFR-SEC-4). The
 * access token is an `HttpOnly` cookie this code cannot read, which is the
 * point, so the handshake carries it the way every same-origin request does:
 * by itself. The server accepts that or a token in the auth payload, which is
 * the mobile app's way in; never a query parameter, which would put a token in
 * access logs and browser history.
 *
 * The server derives rooms from the identity behind that token: `role:{ROLE}`
 * for everyone, plus `guard:{user_id}` for field guards. A client cannot ask to
 * join a room, which is what stops the real-time channel becoming a way around
 * the REST authorisation model (NFR-SEC-5).
 */

/** The events M06 and M07 actually emit — `MODULES_v2.md` §M06. */
export const INCIDENT_CREATED = "incident:created";
export const INCIDENT_STATUS_CHANGED = "incident:status_changed";
export const INCIDENT_ESCALATED = "incident:escalated";
export const CAMERA_HEALTH_CHANGED = "camera:health_changed";
/** B12: the internet link went up or down. Broadcast to every socket. */
export const SYSTEM_UPLINK = "system:uplink";

/**
 * What an incident event carries on the wire.
 *
 * A deliberate subset of `Incident` — enough to decide whether to interrupt
 * somebody and to render a queue row. Detail comes from the REST API, which
 * keeps the socket payload small and stops it becoming a second, drifting copy
 * of `IncidentOut`.
 */
export interface IncidentEventPayload {
  incident_id: string;
  camera_id: string;
  zone_id: string | null;
  crime_class: string;
  source: string;
  priority: string;
  status: string;
  confidence: number;
  weapon_signal: boolean;
  auto_verified: boolean;
  detection_time: string;
  correlation_id: string | null;
  /** Present on `incident:escalated` only (FR-M06-04b). */
  unassignable?: boolean;
}

let socket: Socket | null = null;

export function getSocket(): Socket {
  if (!socket) {
    // Same origin by default: the dev server (and, in deployment, the reverse
    // proxy) forwards `/socket.io` to the API, so the cookie is first-party.
    const url: string | undefined = import.meta.env.VITE_SOCKET_URL;
    socket = io(url, {
      autoConnect: false,
      withCredentials: true,
      // The server refuses an unauthenticated handshake, so a client that
      // reconnected forever without a token would hammer it pointlessly. The
      // cap keeps a genuinely-down server from being retried every second.
      reconnection: true,
      reconnectionDelay: 1000,
      reconnectionDelayMax: 10000,
      // Match the server, which is configured for TCP transports.
      transports: ["websocket", "polling"],
    });
  }
  return socket;
}

/**
 * Connect, if not already. The cookie the browser holds at that moment is the
 * credential; the server derives room membership from it at handshake, and
 * re-derives it every five minutes (FR-M01-14).
 */
export function connectSocket(): void {
  const s = getSocket();
  if (!s.connected) s.connect();
}

export function disconnectSocket(): void {
  if (socket?.connected) socket.disconnect();
}
