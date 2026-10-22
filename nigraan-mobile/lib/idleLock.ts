/**
 * The five-minute lock (FR-M01-11; F3, scene 5).
 *
 * Five minutes without a touch, or five minutes away from the app, puts up
 * the lock screen. A phone left on a guard-post desk or picked up by someone
 * else shows nothing of the estate until its guard's fingerprint or password
 * opens it. The lock is a screen over a live session: assignments still
 * arrive and buzz behind it.
 */

import { useCallback, useEffect, useRef } from 'react';
import { AppState } from 'react-native';

import { locked } from './authSlice';
import { useAppDispatch, useAppSelector } from './store';

export const IDLE_LOCK_MS = 5 * 60_000;

/** Returns a toucher for the root view to call on every touch. */
export function useIdleLock(): () => void {
  const dispatch = useAppDispatch();
  const active = useAppSelector((s) => s.auth.status === 'signedIn' && !s.auth.locked);
  const last = useRef(Date.now());

  const touch = useCallback(() => {
    last.current = Date.now();
  }, []);

  useEffect(() => {
    if (!active) return;
    last.current = Date.now();
    const check = () => {
      if (Date.now() - last.current >= IDLE_LOCK_MS) dispatch(locked());
    };
    const timer = setInterval(check, 15_000);
    const sub = AppState.addEventListener('change', (state) => {
      // Back from the background: the time away counts as idle.
      if (state === 'active') check();
    });
    return () => {
      clearInterval(timer);
      sub.remove();
    };
  }, [active, dispatch]);

  return touch;
}
