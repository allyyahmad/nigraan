/**
 * PanicScreen — M11 guard panic alert.
 *
 * Sends a CRITICAL guard-originated alert through the mock API. If the request
 * fails, the panic payload is queued for offline sync.
 */

import React, { useState } from 'react';
import { View, Text, StyleSheet, Pressable, Alert, ActivityIndicator } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { Ionicons } from '@expo/vector-icons';
import { useAppSelector } from '../../lib/store';
import { selectUser } from '../../lib/authSlice';
import { useSendPanicAlertMutation } from '../../lib/api';
import { enqueue } from '../../lib/offlineQueue';
import type { PanicAlert } from '../../types';

const FALLBACK_COORDS = {
  gps_lat: 31.5204,
  gps_lng: 74.3587,
};

export default function PanicScreen() {
  const user = useAppSelector(selectUser);
  const [sendPanicAlert, { isLoading }] = useSendPanicAlertMutation();
  const [lastSentAt, setLastSentAt] = useState<string | null>(null);

  async function handlePanic() {
    if (!user) {
      Alert.alert('Session required', 'Sign in again before sending panic.');
      return;
    }

    // The same payload object is sent live and, on failure, enqueued for
    // retry — so `panic_id` doubles as the idempotency key. Generate it once
    // here, never inside the catch.
    const payload: PanicAlert = {
      panic_id: `panic-local-${Date.now()}`,
      user_id: user.user_id,
      ts: new Date().toISOString(),
      ...FALLBACK_COORDS,
    };

    try {
      const result = await sendPanicAlert(payload).unwrap();
      setLastSentAt(result.ts);
      Alert.alert('Panic alert sent', 'Security Command has been notified with your current guard identity.');
    } catch {
      await enqueue('PANIC_ALERT', payload);
      Alert.alert('Saved offline', 'Panic alert is queued and will sync when connection is restored.');
    }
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

        <Pressable
          style={({ pressed }) => [
            styles.panicButton,
            pressed && styles.panicButtonPressed,
            isLoading && styles.panicButtonDisabled,
          ]}
          onPress={handlePanic}
          disabled={isLoading}
          accessibilityRole="button"
          accessibilityLabel="Send panic alert"
        >
          {isLoading ? (
            <ActivityIndicator color="#FFFFFF" size="large" />
          ) : (
            <>
              <Ionicons name="alert" size={54} color="#FFFFFF" />
              <Text style={styles.panicText}>SEND PANIC</Text>
            </>
          )}
        </Pressable>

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
