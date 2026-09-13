/**
 * PanicScreen — FR-M11-07.
 *
 * Raises a CRITICAL incident, already `VERIFIED`, on every dashboard. If the
 * request fails it is queued for offline sync (FR-M11-08) under the same
 * `client_action_id`, so a press that reached the server but lost its response
 * cannot become two emergencies.
 *
 * **The confirm-or-cancel window is the requirement, not a nicety.** FR-M11-07
 * asks for it in as many words and says why: *"the confirm window prevents
 * accidental activation from a pocketed device."* This screen had no window at
 * all — a single press sent it — which on a phone in a uniform pocket means a
 * CRITICAL incident, an auto-dispatch and a guard walking to nothing. Five
 * seconds is long enough to notice and cancel, short enough that somebody who
 * means it is not left waiting.
 *
 * **Nothing about this is hardware.** The button is this screen; the rationale
 * above is only coherent for a touchscreen in a pocket. `PanicSource` on the
 * server leaves room for a fixed panic button later, and nothing here depends
 * on one existing.
 */

import React, { useCallback, useEffect, useRef, useState } from 'react';
import { View, Text, StyleSheet, Pressable, Alert, ActivityIndicator } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { Ionicons } from '@expo/vector-icons';
import { useAppSelector } from '../../lib/store';
import { selectUser } from '../../lib/authSlice';
import { useSendPanicAlertMutation } from '../../lib/api';
import { enqueue } from '../../lib/offlineQueue';
import type { PanicRequest } from '../../types';
import { newActionId } from '../../lib/actionId';

/** FR-M11-07's confirm-or-cancel window, in seconds. */
const CONFIRM_SECONDS = 5;

export default function PanicScreen() {
  const user = useAppSelector(selectUser);
  const [sendPanicAlert, { isLoading }] = useSendPanicAlertMutation();
  const [lastSentAt, setLastSentAt] = useState<string | null>(null);
  const [countdown, setCountdown] = useState<number | null>(null);
  const armed = countdown !== null;

  const send = useCallback(async () => {
    if (!user) {
      Alert.alert('Session required', 'Sign in again before sending panic.');
      return;
    }

    // **No camera and no coordinates.** Asking a guard which camera covers the
    // corner they are standing in is a question only a map can answer, and this
    // screen is being used one-handed. The server resolves it: nearest camera
    // to the position it has for this guard, else their active assignment.
    //
    // Sending a live fix would be better still and needs `expo-location`
    // permissions the app does not yet request — the same 30-second pings
    // FR-M08-02 wants. Until that lands the server uses the last fix the duty
    // toggle stored, which is stale but real.
    //
    // ONE id for this logical press, reused by the offline retry below: a press
    // that reached the server but lost its response must not become two
    // CRITICAL incidents (FR-M11-08, FR-M06-06).
    const payload: PanicRequest = { client_action_id: newActionId() };

    try {
      const result = await sendPanicAlert(payload).unwrap();
      setLastSentAt(result.ts);
      Alert.alert('Panic alert sent', 'Security Command has been notified.');
    } catch {
      await enqueue('PANIC_ALERT', payload);
      Alert.alert('Saved offline', 'Panic alert is queued and will sync when connection is restored.');
    }
  }, [user, sendPanicAlert]);

  // The countdown. Cleared on unmount so navigating away cancels rather than
  // firing from a screen the guard has left.
  const sendRef = useRef(send);
  sendRef.current = send;
  useEffect(() => {
    if (countdown === null) return;
    if (countdown === 0) {
      setCountdown(null);
      void sendRef.current();
      return;
    }
    const timer = setTimeout(() => setCountdown((n) => (n === null ? null : n - 1)), 1000);
    return () => clearTimeout(timer);
  }, [countdown]);

  function handlePanic() {
    setCountdown(CONFIRM_SECONDS);
  }

  function handleCancel() {
    setCountdown(null);
  }

  const sentLabel = lastSentAt
    ? new Date(lastSentAt).toLocaleTimeString([], {
        hour: '2-digit',
        minute: '2-digit',
      })
    : null;

  return (
    <SafeAreaView style={styles.safe} edges={['top']}>
      <View style={styles.container}>
        <View style={styles.header}>
          <Text style={styles.kicker}>EMERGENCY</Text>
          <Text style={styles.title}>Panic Alert</Text>
          <Text style={styles.subtitle}>
            Sends your guard ID and last known location to Security Command.
          </Text>
        </View>

        {/* **One button, two states.** While armed it becomes Cancel — the
            same place the thumb already is, because a guard who pressed by
            accident should not have to find a second control. FR-M11-07's
            confirm window is only a safeguard if cancelling is easier than
            letting it fire. */}
        <Pressable
          style={({ pressed }) => [
            styles.panicButton,
            pressed && styles.panicButtonPressed,
            isLoading && styles.panicButtonDisabled,
            armed && styles.panicButtonArmed,
          ]}
          onPress={armed ? handleCancel : handlePanic}
          disabled={isLoading}
          accessibilityRole="button"
          accessibilityLabel={
            armed ? `Cancel panic alert, sending in ${countdown} seconds` : 'Send panic alert'
          }
        >
          {isLoading ? (
            <ActivityIndicator color="#FFFFFF" size="large" />
          ) : armed ? (
            <>
              <Text style={styles.countdownText}>{countdown}</Text>
              <Text style={styles.panicText}>TAP TO CANCEL</Text>
            </>
          ) : (
            <>
              <Ionicons name="alert" size={54} color="#FFFFFF" />
              <Text style={styles.panicText}>SEND PANIC</Text>
            </>
          )}
        </Pressable>

        {armed && (
          <Text style={styles.armedHint} accessibilityLiveRegion="polite">
            Sending in {countdown}s — tap the button to stop.
          </Text>
        )}

        <View style={styles.statusBox}>
          <View style={styles.statusRow}>
            <Text style={styles.statusLabel}>Guard</Text>
            <Text style={styles.statusValue}>{user?.full_name ?? 'Unknown'}</Text>
          </View>
          <View style={styles.statusRow}>
            <Text style={styles.statusLabel}>Location</Text>
            <Text style={styles.statusValue}>Last known LAN position</Text>
          </View>
          <View style={styles.statusRow}>
            <Text style={styles.statusLabel}>Last sent</Text>
            <Text style={styles.statusValue}>{sentLabel ?? 'Not sent yet'}</Text>
          </View>
        </View>
      </View>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  safe: {
    flex: 1,
    backgroundColor: '#0A0A0F',
  },
  container: {
    flex: 1,
    padding: 20,
    justifyContent: 'space-between',
  },
  header: {
    paddingTop: 16,
  },
  kicker: {
    color: '#DC2626',
    fontSize: 12,
    fontWeight: '800',
    letterSpacing: 1.4,
    marginBottom: 8,
  },
  title: {
    color: '#F9FAFB',
    fontSize: 34,
    fontWeight: '900',
    letterSpacing: 0,
    marginBottom: 8,
  },
  subtitle: {
    color: '#9CA3AF',
    fontSize: 15,
    lineHeight: 22,
    maxWidth: 320,
  },
  panicButton: {
    alignSelf: 'center',
    width: 260,
    height: 260,
    borderRadius: 130,
    backgroundColor: '#DC2626',
    alignItems: 'center',
    justifyContent: 'center',
    borderWidth: 10,
    borderColor: '#7F1D1D',
    shadowColor: '#DC2626',
    shadowOpacity: 0.42,
    shadowRadius: 30,
    shadowOffset: { width: 0, height: 14 },
    elevation: 10,
  },
  panicButtonPressed: {
    transform: [{ scale: 0.97 }],
    backgroundColor: '#B91C1C',
  },
  panicButtonArmed: {
    backgroundColor: '#B45309',
  },
  countdownText: {
    color: '#FFFFFF',
    fontSize: 54,
    fontWeight: '800',
    lineHeight: 58,
  },
  armedHint: {
    color: '#FCD34D',
    fontSize: 13,
    textAlign: 'center',
    marginTop: 12,
  },
  panicButtonDisabled: {
    opacity: 0.75,
  },
  panicText: {
    color: '#FFFFFF',
    fontSize: 24,
    fontWeight: '900',
    letterSpacing: 1.1,
    marginTop: 12,
  },
  statusBox: {
    backgroundColor: '#111827',
    borderWidth: 1,
    borderColor: '#1F2937',
    borderRadius: 10,
    padding: 16,
    gap: 12,
  },
  statusRow: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    gap: 14,
  },
  statusLabel: {
    color: '#6B7280',
    fontSize: 12,
    fontWeight: '700',
    letterSpacing: 0.7,
  },
  statusValue: {
    color: '#D1D5DB',
    fontSize: 13,
    flex: 1,
    textAlign: 'right',
  },
});
