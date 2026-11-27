/**
 * Push, the second path to the guard (FR-M11-01; F3, scene 5).
 *
 * The LAN socket is the first path (BDR-009). Push reaches a phone the socket
 * cannot, off the estate's Wi-Fi or with the app closed: after sign-in the
 * phone's Expo push address goes to the server, which sends through Expo's
 * push service (FCM on Android, `notifications/push.py`), and a tap on the
 * notification opens the incident (the same route the app uses).
 *
 * The address needs the app's Expo project id (`extra.eas.projectId`, set by
 * `eas init`; see deploy/README.md). Without it, or without permission, push
 * is off and Settings says why in words; the socket still delivers while the
 * app is open.
 */

import Constants from 'expo-constants';
import * as Notifications from 'expo-notifications';
import { useRouter } from 'expo-router';
import { useEffect, useSyncExternalStore } from 'react';
import { Platform } from 'react-native';

import { usePushTokenMutation } from './api';

Notifications.setNotificationHandler({
  handleNotification: async () => ({ shouldShowAlert: true, shouldPlaySound: true, shouldSetBadge: false }),
});

/** Whether this phone receives push, for Settings to say in words. */
export type PushState = 'checking' | 'on' | 'denied' | 'noProject' | 'unavailable' | 'failed';

let state: PushState = 'checking';
const listeners = new Set<() => void>();

function setState(next: PushState): void {
  state = next;
  listeners.forEach((l) => l());
}

export function usePushState(): PushState {
  return useSyncExternalStore(
    (l) => {
      listeners.add(l);
      return () => listeners.delete(l);
    },
    () => state,
  );
}

/** The Expo project this build belongs to, which the push address is issued for. */
function projectId(): string | undefined {
  const fromConfig = (Constants.expoConfig?.extra as { eas?: { projectId?: string } } | undefined)?.eas
    ?.projectId;
  return fromConfig || Constants.easConfig?.projectId || undefined;
}

/** Ask for permission and register this phone's push address with the server. */
async function registerPush(register: (token: string) => Promise<unknown>, cancelled: () => boolean) {
  if (Platform.OS === 'android') {
    await Notifications.setNotificationChannelAsync('dispatch', {
      name: 'Assignments',
      importance: Notifications.AndroidImportance.MAX,
      vibrationPattern: [0, 700, 300, 700],
      sound: 'default',
    });
  }
  const id = projectId();
  if (!id) {
    setState('noProject');
    return;
  }
  const { status } = await Notifications.requestPermissionsAsync();
  if (cancelled()) return;
  if (status !== 'granted') {
    setState('denied');
    return;
  }
  let token: string;
  try {
    token = (await Notifications.getExpoPushTokenAsync({ projectId: id })).data;
  } catch {
    // A simulator, or a phone without Google Play services.
    setState('unavailable');
    return;
  }
  if (cancelled()) return;
  try {
    await register(token);
    setState('on');
  } catch {
    setState('failed');
  }
}

/** Register this phone's push address while signed in; open an incident from a tapped notification. */
export function usePush(signedIn: boolean): void {
  const router = useRouter();
  const [register] = usePushTokenMutation();

  useEffect(() => {
    if (!signedIn) return;
    if (Platform.OS === 'web') {
      setState('unavailable');
      return;
    }
    let cancelled = false;
    setState('checking');
    registerPush(
      (token) => register({ token }).unwrap(),
      () => cancelled,
    ).catch(() => setState('failed'));
    return () => {
      cancelled = true;
    };
  }, [signedIn, register]);

  useEffect(() => {
    if (Platform.OS === 'web') return;
    const open = (response: Notifications.NotificationResponse | null) => {
      const id = response?.notification.request.content.data?.incident_id;
      if (typeof id === 'string') router.push({ pathname: '/incident/[id]', params: { id } });
    };
    Notifications.getLastNotificationResponseAsync()
      .then(open)
      .catch(() => undefined);
    const sub = Notifications.addNotificationResponseReceivedListener(open);
    return () => sub.remove();
  }, [router]);
}
