/**
 * The LAN socket: how an assignment reaches the guard (BDR-009, FR-M06-12;
 * F3, scene 5).
 *
 * The dispatch arrives as a `notification` in the guard's own room, and the
 * phone answers `notification:ack`, which is what lets the server record it
 * as delivered rather than merely sent (FR-M06-09b): a dispatch nobody
 * received must not look like one received and ignored. Status changes to the
 * guard's incidents arrive as `incident:status_changed` and refresh the list.
 *
 * A colleague's panic arrives the same way, as a `notification` with the
 * trigger `PANIC`, to every guard on duty (FR-M11-07a), and the estate's
 * internet link as `system:uplink`, so the phone can say the link is down
 * while the estate's own network carries on (NFR-PART-3).
 *
 * The server closes a socket whose token has expired (its five-minute sweep)
 * and does not reconnect it; the app renews the token and reconnects. While
 * the server is unreachable socket.io retries on its own, up to ten seconds
 * apart.
 */

import { useSyncExternalStore } from 'react';
import { Vibration } from 'react-native';
import { io, type Socket } from 'socket.io-client';

import { nigraanApi } from './api';
import { flush } from './outbox';
import { getServerUrl } from './serverUrl';
import { accessToken, renew } from './session';
import type { AppDispatch } from './store';

export type Link = 'connecting' | 'live' | 'offline';

export interface Help {
  incident_id: string;
  raised_by: string | null;
  camera_name: string | null;
  at: number;
}

export interface Arrival {
  incident_id: string;
  crime_class: string;
  priority: string;
  /** The camera's name as the message carried it, before the list has the assignment. */
  camera_name: string | null;
  /** Where it came from: a guard's panic is named as one, not by its empty class. */
  source: string | null;
  at: number;
}

let socket: Socket | null = null;
let link: Link = 'offline';
let arrival: Arrival | null = null;
let help: Help | null = null;
const listeners = new Set<() => void>();

function emit(): void {
  listeners.forEach((l) => l());
}
function setLink(next: Link): void {
  link = next;
  emit();
}

function subscribe(listener: () => void): () => void {
  listeners.add(listener);
  return () => listeners.delete(listener);
}

export function useLink(): Link {
  return useSyncExternalStore(subscribe, () => link);
}

/** The newest assignment, until the guard opens or dismisses it. */
export function useArrival(): Arrival | null {
  return useSyncExternalStore(subscribe, () => arrival);
}

/** A colleague's panic, until the guard has seen it. */
export function useHelp(): Help | null {
  return useSyncExternalStore(subscribe, () => help);
}

export function clearHelp(): void {
  help = null;
  emit();
}

export function clearArrival(): void {
  arrival = null;
  emit();
}

/** A long buzz, a pause, a long buzz: hard to miss in a pocket. */
const DISPATCH_PATTERN = [0, 700, 300, 700];
/** Short and urgent, over and over: a colleague in trouble. */
const PANIC_PATTERN = [0, 300, 150, 300, 150, 300, 150, 300];

export async function connect(dispatch: AppDispatch): Promise<void> {
  if (socket) return;
  const base = (await getServerUrl()).replace(/\/api\/v1\/?$/, '');
  const s = io(base, {
    autoConnect: false,
    transports: ['websocket'],
    reconnectionDelay: 1000,
    reconnectionDelayMax: 10_000,
    auth: (cb) => {
      accessToken().then((token) => cb({ token }));
    },
  });
  socket = s;
  const refresh = () => dispatch(nigraanApi.util.invalidateTags([{ type: 'Assignment', id: 'LIST' }]));

  s.on('connect', () => {
    setLink('live');
    // Whatever happened while the link was down is not replayed; what the
    // guard did meanwhile is sent now.
    refresh();
    void flush();
  });
  s.on('disconnect', async (reason) => {
    setLink(reason === 'io client disconnect' ? 'offline' : 'connecting');
    if (reason === 'io server disconnect') {
      // Expired or revoked: renew, then reconnect, or the session is over.
      try {
        if (await renew()) s.connect();
      } catch {
        setTimeout(() => s.connect(), 5000);
      }
    }
  });
  s.on('connect_error', async () => {
    setLink('connecting');
    if (!s.active) {
      try {
        if (await renew()) s.connect();
      } catch {
        setTimeout(() => s.connect(), 5000);
      }
    }
  });

  s.on(
    'notification',
    (payload: {
      trigger?: string;
      incident_id?: string;
      crime_class?: string;
      priority?: string;
      raised_by?: string;
      camera_name?: string;
      source?: string;
    }) => {
      if (!payload?.incident_id) return;
      s.emit('notification:ack', { incident_id: payload.incident_id });
      if (payload.trigger === 'PANIC') {
        help = {
          incident_id: payload.incident_id,
          raised_by: payload.raised_by ?? null,
          camera_name: payload.camera_name ?? null,
          at: Date.now(),
        };
        Vibration.vibrate(PANIC_PATTERN);
        emit();
        return;
      }
      if (payload.trigger === 'DISPATCHED') {
        arrival = {
          incident_id: payload.incident_id,
          crime_class: payload.crime_class ?? 'UNCLASSIFIED',
          priority: payload.priority ?? 'HIGH',
          // Where, from the message itself: the assignment list catches up a
          // moment later, and until then the sheet said what but not where.
          camera_name: payload.camera_name ?? null,
          source: payload.source ?? null,
          at: Date.now(),
        };
        Vibration.vibrate(DISPATCH_PATTERN);
        emit();
      }
      refresh();
    },
  );
  s.on('incident:status_changed', () => {
    refresh();
    dispatch(nigraanApi.util.invalidateTags(['Lookout']));
  });
  // The control room shared (or stopped sharing) people to look out for: fetch them. A short buzz
  // only for a share; a lookout ending is not something to look at the phone for.
  s.on('lookout:updated', (payload: { shared?: boolean } = {}) => {
    if (payload.shared !== false) Vibration.vibrate(400);
    dispatch(nigraanApi.util.invalidateTags(['Lookout']));
  });
  s.on('system:uplink', () => dispatch(nigraanApi.util.invalidateTags(['System'])));

  setLink('connecting');
  s.connect();
}

export function disconnect(): void {
  socket?.disconnect();
  socket?.removeAllListeners();
  socket = null;
  arrival = null;
  help = null;
  setLink('offline');
}
