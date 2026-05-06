/**
 * Offline action queue backed by AsyncStorage.
 *
 * When the device has no network, guard actions (incident transitions, duty
 * status changes, panic alerts) are enqueued here.  A flush is attempted on
 * app foreground / network reconnect — callers own that scheduling.
 *
 * Key: "nigraan.offlineQueue" → JSON array of OfflineQueueEntry
 */

import AsyncStorage from '@react-native-async-storage/async-storage';
import type { OfflineQueueEntry, OfflineActionType } from '../types';

const QUEUE_KEY = 'nigraan.offlineQueue';

async function readQueue(): Promise<OfflineQueueEntry[]> {
  const raw = await AsyncStorage.getItem(QUEUE_KEY);
  if (!raw) return [];
  try {
    return JSON.parse(raw) as OfflineQueueEntry[];
  } catch {
    return [];
  }
}

async function writeQueue(entries: OfflineQueueEntry[]): Promise<void> {
  await AsyncStorage.setItem(QUEUE_KEY, JSON.stringify(entries));
}

export async function enqueue(
  type: OfflineActionType,
  payload: OfflineQueueEntry['payload'],
): Promise<void> {
  const queue = await readQueue();
  const entry: OfflineQueueEntry = {
    id: `oq-${Date.now()}-${Math.random().toString(36).slice(2, 8)}`,
    type,
    payload,
    queued_at: new Date().toISOString(),
    retry_count: 0,
  };
  queue.push(entry);
  await writeQueue(queue);
}

export async function getQueue(): Promise<OfflineQueueEntry[]> {
  return readQueue();
}

export async function removeEntry(id: string): Promise<void> {
  const queue = await readQueue();
  await writeQueue(queue.filter((e) => e.id !== id));
}

export async function incrementRetry(id: string): Promise<void> {
  const queue = await readQueue();
  const updated = queue.map((e) =>
    e.id === id ? { ...e, retry_count: e.retry_count + 1 } : e,
  );
  await writeQueue(updated);
}

export async function clearQueue(): Promise<void> {
  await AsyncStorage.removeItem(QUEUE_KEY);
}

/**
 * Attempt to flush the offline queue against the provided dispatcher.
 *
 * `dispatch` should call the real RTK mutation or any async function that
 * returns a resolved promise on success or throws on failure.
 *
 * Successfully sent entries are removed; failed ones have their retry_count
 * incremented.  Entries with retry_count >= MAX_RETRIES are dropped.
 */
const MAX_RETRIES = 5;

export async function flushQueue(
  dispatch: (entry: OfflineQueueEntry) => Promise<void>,
): Promise<void> {
  const queue = await readQueue();
  for (const entry of queue) {
    if (entry.retry_count >= MAX_RETRIES) {
      await removeEntry(entry.id);
      continue;
    }
    try {
      await dispatch(entry);
      await removeEntry(entry.id);
    } catch {
      await incrementRetry(entry.id);
    }
  }
}
