/**
 * Push, the second path to the guard (FR-M11-01; F3, scene 5).
 *
 * The LAN socket is the first path (BDR-009). Push reaches a phone the socket
 * cannot, off the estate's Wi-Fi or with the app closed: the phone's FCM
 * address goes to the server after sign-in, and a tap on the notification
 * opens the incident (`nigraan://incident/{id}`, the same route the app uses).
 *
 * The server sends through FCM once it has a Firebase service account; until
 * then its FCM channel reports itself unconfigured rather than pretending
 * (`notifications/channels.py`), and this half waits ready.
 */

import * as Notifications from 'expo-notifications';
import { useRouter } from 'expo-router';
import { useEffect } from 'react';
import { Platform } from 'react-native';

import { usePushTokenMutation } from './api';

Notifications.setNotificationHandler({
  handleNotification: async () => ({ shouldShowAlert: true, shouldPlaySound: true, shouldSetBadge: false }),
});

/** Register this phone's push address while signed in; open an incident from a tapped notification. */
export function usePush(signedIn: boolean): void {
  const router = useRouter();
  const [register] = usePushTokenMutation();

  useEffect(() => {
    if (!signedIn || Platform.OS === 'web') return;
    let cancelled = false;
    (async () => {
      try {
        if (Platform.OS === 'android') {
          await Notifications.setNotificationChannelAsync('dispatch', {
            name: 'Assignments',
            importance: Notifications.AndroidImportance.MAX,
            vibrationPattern: [0, 700, 300, 700],
          });
        }
        const { status } = await Notifications.requestPermissionsAsync();
        if (status !== 'granted' || cancelled) return;
        const { data } = await Notifications.getDevicePushTokenAsync();
        if (!cancelled) await register({ token: String(data) });
      } catch {
        // No push on this device (a simulator, no Play services): the socket remains.
      }
    })();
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
