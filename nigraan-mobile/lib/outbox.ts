/**
 * The guard's actions, kept until the server has them (FR-M11-08, -09; F4,
 * scene 4).
 *
 * Every step a guard takes (accept, decline, on scene, resolve, duty, panic)
 * is written here first with its own `client_action_id`, shown at once as if
 * done, and sent; if the server cannot be reached it stays, and is sent again
 * when the link returns (on reconnecting, on coming back to the app, and every
 * ten seconds while anything waits), well inside the 30 seconds FR-M11-08
 * allows. The server treats a repeated `client_action_id` as the same action
 * (FR-M06-06), so a send whose answer was lost cannot apply twice.
 *
 * **Each action says where it is** (FR-M11-09): waiting, sending, sent, or
 * refused with the server's reason. A refusal is not retried: the server said
 * no (the incident moved on, the session ended), and sending it again would
 * only say no again.
 */

import AsyncStorage from '@react-native-async-storage/async-storage';
import { useSyncExternalStore } from 'react';

import { newActionId } from './actionId';
import { getServerUrl } from './serverUrl';
import { accessToken, renew } from './session';
import type { DutyStatus, GuardOutcome, IncidentStatus, RejectionReason } from '../types';

export type ActionState = 'waiting' | 'sending' | 'sent' | 'refused';

export type Action =
  | {
      kind: 'transition';
      incident_id: string;
      to: IncidentStatus;
      guard_outcome?: GuardOutcome;
      rejection_reason?: RejectionReason;
    }
  | { kind: 'duty'; status: DutyStatus; lat?: number; lng?: number }
  | { kind: 'panic'; lat?: number; lng?: number };

export type Entry = Action & {
  id: string;
  client_action_id: string;
  state: ActionState;
  queued_at: number;
  sent_at?: number;
  refusal?: string;
};

const KEY = 'nigraan.outbox';
/** How long a sent action stays visible as "sent" before it is cleared. */
const SHOW_SENT_MS = 60_000;
const RETRY_MS = 10_000;

let entries: Entry[] = [];
let loaded = false;
let flushing: Promise<void> | null = null;
let onSent: ((entry: Entry) => void) | null = null;
const listeners = new Set<() => void>();

function emit(): void {
  listeners.forEach((l) => l());
}

async function save(): Promise<void> {
  // Sent ones are not kept across a restart: the server has them.
  await AsyncStorage.setItem(KEY, JSON.stringify(entries.filter((e) => e.state !== 'sent'))).catch(
    () => undefined,
  );
}

function update(id: string, change: Partial<Entry>): void {
  entries = entries.map((e) => (e.id === id ? ({ ...e, ...change } as Entry) : e));
  emit();
  void save();
}

/** Read what was left from last time; a send in flight then counts as waiting. */
export async function loadOutbox(sent: (entry: Entry) => void): Promise<void> {
  onSent = sent;
  if (loaded) return;
  loaded = true;
  try {
    const raw = await AsyncStorage.getItem(KEY);
    const stored = raw ? (JSON.parse(raw) as Entry[]) : [];
    entries = stored.map((e) => (e.state === 'sending' ? { ...e, state: 'waiting' } : e));
  } catch {
    entries = [];
  }
  emit();
  setInterval(() => {
    const now = Date.now();
    const before = entries.length;
    entries = entries.filter((e) => !(e.state === 'sent' && now - (e.sent_at ?? 0) > SHOW_SENT_MS));
    if (entries.length !== before) emit();
    if (entries.some((e) => e.state === 'waiting')) void flush();
  }, RETRY_MS);
  void flush();
}

function route(entry: Entry): { path: string; method: string; body: unknown } {
  switch (entry.kind) {
    case 'transition':
      return {
        path: `/incidents/${entry.incident_id}/transitions`,
        method: 'POST',
        body: {
          to: entry.to,
          guard_outcome: entry.guard_outcome,
          rejection_reason: entry.rejection_reason,
          client_action_id: entry.client_action_id,
        },
      };
    case 'duty':
      return {
        path: '/guards/me/duty',
        method: 'POST',
        body: { status: entry.status, lat: entry.lat, lng: entry.lng },
      };
    case 'panic':
      return {
        path: '/guards/me/panic',
        method: 'POST',
        body: { lat: entry.lat, lng: entry.lng, client_action_id: entry.client_action_id },
      };
  }
}

type Outcome = { ok: true } | { ok: false; retry: boolean; detail: string };

async function send(entry: Entry): Promise<Outcome> {
  const { path, method, body } = route(entry);
  const base = await getServerUrl();
  const attempt = async (token: string | null) =>
    fetch(`${base}${path}`, {
      method,
      headers: { 'content-type': 'application/json', ...(token ? { authorization: `Bearer ${token}` } : {}) },
      body: JSON.stringify(body),
    });
  let response: Response;
  try {
    response = await attempt(await accessToken());
    if (response.status === 401) {
      const fresh = await renew();
      if (!fresh) return { ok: false, retry: false, detail: 'signed out' };
      response = await attempt(fresh);
    }
  } catch {
    return { ok: false, retry: true, detail: '' };
  }
  if (response.ok) return { ok: true };
  if (response.status >= 500 || response.status === 429) return { ok: false, retry: true, detail: '' };
  let detail = '';
  try {
    const data = (await response.json()) as { detail?: unknown };
    detail = typeof data.detail === 'string' ? data.detail : '';
  } catch {
    // The status is the answer.
  }
  return { ok: false, retry: false, detail };
}

/** Send everything waiting, oldest first, one at a time. */
export function flush(): Promise<void> {
  if (!flushing) {
    flushing = (async () => {
      for (const entry of entries.filter((e) => e.state === 'waiting')) {
        update(entry.id, { state: 'sending' });
        const outcome = await send(entry);
        if (outcome.ok) {
          update(entry.id, { state: 'sent', sent_at: Date.now() });
          onSent?.(entry);
        } else if (outcome.retry) {
          update(entry.id, { state: 'waiting' });
          // The link is down: the rest would fail the same way.
          break;
        } else {
          update(entry.id, { state: 'refused', refusal: outcome.detail });
        }
      }
    })().finally(() => {
      flushing = null;
    });
  }
  return flushing;
}

/** Keep an action and send it. Returns its entry id. */
export function submit(action: Action): string {
  const entry = {
    ...action,
    id: `ob-${Date.now()}-${Math.random().toString(36).slice(2, 8)}`,
    client_action_id: newActionId(),
    state: 'waiting',
    queued_at: Date.now(),
  } as Entry;
  entries = [...entries, entry];
  emit();
  void save();
  void flush();
  return entry.id;
}

/** Forget a refused action once the guard has seen why. */
export function dismiss(id: string): void {
  entries = entries.filter((e) => e.id !== id);
  emit();
  void save();
}

export function clearOutbox(): void {
  entries = [];
  emit();
  void AsyncStorage.removeItem(KEY).catch(() => undefined);
}

function subscribe(listener: () => void): () => void {
  listeners.add(listener);
  return () => listeners.delete(listener);
}

export function useOutbox(): Entry[] {
  return useSyncExternalStore(subscribe, () => entries);
}

/** How long a sent action still shows over the server's answer, while the list refreshes. */
const BRIDGE_MS = 5_000;

function counts(e: Entry, now: number): boolean {
  if (e.state === 'refused') return false;
  return e.state !== 'sent' || now - (e.sent_at ?? 0) < BRIDGE_MS;
}

/** The status an incident shows: its newest transition still on its way, else the server's. */
export function shownStatus(
  all: Entry[],
  incidentId: string,
  server: IncidentStatus,
  now = Date.now(),
): IncidentStatus {
  const mine = all.filter(
    (e): e is Extract<Entry, { kind: 'transition' }> =>
      e.kind === 'transition' && e.incident_id === incidentId && counts(e, now),
  );
  return mine.length ? mine[mine.length - 1].to : server;
}

/** The duty the guard shows: the newest duty change still on its way, else the server's. */
export function shownDuty(all: Entry[], server: DutyStatus, now = Date.now()): DutyStatus {
  const mine = all.filter((e): e is Extract<Entry, { kind: 'duty' }> => e.kind === 'duty' && counts(e, now));
  return mine.length ? mine[mine.length - 1].status : server;
}
