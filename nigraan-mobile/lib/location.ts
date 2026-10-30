/**
 * The guard's position, every 30 seconds while on duty and the app is open
 * (FR-M11-11, FR-M08-02; F3, scene 5).
 *
 * **Only on duty.** The server refuses a position from a guard off duty, and
 * the app does not take one: a guard who has gone home is not tracked. Thirty
 * seconds is the requirement's ceiling and the rate the command map refreshes
 * at; faster spends the battery on readings nobody draws.
 */

import * as Location from 'expo-location';
import { useEffect, useState } from 'react';

import { useReportPositionMutation } from './api';

export const GPS_INTERVAL_MS = 30_000;

export type GpsState = 'off' | 'denied' | 'reporting';

/** A single fix for an action that wants one now (going on duty, the panic button). */
export async function currentFix(): Promise<{ lat: number; lng: number } | null> {
  try {
    const { status } = await Location.getForegroundPermissionsAsync();
    if (status !== 'granted') return null;
    const fix = await Location.getCurrentPositionAsync({ accuracy: Location.Accuracy.High });
    return { lat: fix.coords.latitude, lng: fix.coords.longitude };
  } catch {
    return null;
  }
}

export function useGpsReporting(onDuty: boolean): GpsState {
  const [report] = useReportPositionMutation();
  const [state, setState] = useState<GpsState>('off');

  useEffect(() => {
    if (!onDuty) {
      setState('off');
      return;
    }
    let stopped = false;
    let timer: ReturnType<typeof setInterval> | null = null;

    const ping = async () => {
      const fix = await currentFix();
      if (fix && !stopped) report(fix);
    };

    (async () => {
      const { status } = await Location.requestForegroundPermissionsAsync().catch(() => ({
        status: 'denied',
      }));
      if (stopped) return;
      if (status !== 'granted') {
        setState('denied');
        return;
      }
      setState('reporting');
      await ping();
      timer = setInterval(ping, GPS_INTERVAL_MS);
    })();

    return () => {
      stopped = true;
      if (timer) clearInterval(timer);
    };
  }, [onDuty, report]);

  return state;
}
