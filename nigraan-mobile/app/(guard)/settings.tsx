/**
 * SettingsScreen — guard account and offline queue status.
 */

import React, { useCallback, useState } from 'react';
import {
  View,
  Text,
  StyleSheet,
  Pressable,
  Alert,
  Switch,
} from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { useFocusEffect } from '@react-navigation/native';
import { useRouter } from 'expo-router';
import { useAppDispatch, useAppSelector } from '../../lib/store';
import {
  logoutAndClear,
  selectBiometricOptIn,
  selectDutyStatus,
  selectUser,
  setBiometricOptIn,
} from '../../lib/authSlice';
import { useLogoutMutation } from '../../lib/api';
import { getQueue } from '../../lib/offlineQueue';
import { setBiometricOptIn as persistBiometricOptIn } from '../../lib/secureStore';

export default function SettingsScreen() {
  const router = useRouter();
  const dispatch = useAppDispatch();
  const user = useAppSelector(selectUser);
  const dutyStatus = useAppSelector(selectDutyStatus);
  const biometricOptIn = useAppSelector(selectBiometricOptIn);
  const [logout] = useLogoutMutation();
  const [queuedCount, setQueuedCount] = useState(0);

  useFocusEffect(
    useCallback(() => {
      let mounted = true;
      getQueue().then((entries) => {
        if (mounted) setQueuedCount(entries.length);
      });
      return () => {
        mounted = false;
      };
    }, []),
  );

  async function handleBiometricToggle(value: boolean) {
    dispatch(setBiometricOptIn(value));
    await persistBiometricOptIn(value);
  }

  async function handleLogout() {
    try {
      await logout().unwrap();
    } catch {
      // Local logout should still succeed if the device is offline.
    }
    await dispatch(logoutAndClear()).unwrap();
    router.replace('/');
  }

  return (
    <SafeAreaView style={styles.safe} edges={['top']}>
      <View style={styles.container}>
        <View>
          <Text style={styles.kicker}>FIELD APP</Text>
          <Text style={styles.title}>Settings</Text>
        </View>

        <View style={styles.card}>
          <Text style={styles.cardLabel}>SIGNED IN</Text>
          <Text style={styles.name}>{user?.full_name ?? 'Guard'}</Text>
          <Text style={styles.muted}>{user?.email ?? 'No email loaded'}</Text>
          <Text style={styles.muted}>Duty: {dutyStatus.replace(/_/g, ' ')}</Text>
        </View>

        <View style={styles.card}>
          <View style={styles.row}>
            <View style={styles.rowText}>
              <Text style={styles.settingTitle}>Biometric sign-in</Text>
              <Text style={styles.muted}>Enable after next successful login.</Text>
            </View>
            <Switch
              value={biometricOptIn}
              onValueChange={handleBiometricToggle}
              thumbColor={biometricOptIn ? '#DC2626' : '#6B7280'}
              trackColor={{ false: '#374151', true: '#7F1D1D' }}
            />
          </View>
        </View>

        <View style={styles.card}>
          <Text style={styles.cardLabel}>OFFLINE QUEUE</Text>
          <Text style={styles.queueCount}>{queuedCount}</Text>
          <Text style={styles.muted}>
            Pending guard updates stored on this device.
          </Text>
        </View>

        <Pressable
          style={({ pressed }) => [
            styles.logoutButton,
            pressed && styles.logoutButtonPressed,
          ]}
          onPress={() =>
            Alert.alert('Sign out?', 'This clears the local session.', [
              { text: 'Cancel', style: 'cancel' },
              { text: 'Sign out', style: 'destructive', onPress: handleLogout },
            ])
          }
          accessibilityRole="button"
          accessibilityLabel="Sign out"
        >
          <Text style={styles.logoutText}>SIGN OUT</Text>
        </Pressable>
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
    padding: 16,
    gap: 16,
  },
  kicker: {
    color: '#DC2626',
    fontSize: 12,
    fontWeight: '800',
    letterSpacing: 1.4,
    marginTop: 8,
    marginBottom: 8,
  },
  title: {
    color: '#F9FAFB',
    fontSize: 30,
    fontWeight: '900',
    letterSpacing: 0,
  },
  card: {
    backgroundColor: '#111827',
    borderWidth: 1,
    borderColor: '#1F2937',
    borderRadius: 10,
    padding: 16,
  },
  cardLabel: {
    color: '#6B7280',
    fontSize: 11,
    fontWeight: '800',
    letterSpacing: 1,
    marginBottom: 8,
  },
  name: {
    color: '#F9FAFB',
    fontSize: 20,
    fontWeight: '800',
    marginBottom: 4,
  },
  muted: {
    color: '#9CA3AF',
    fontSize: 14,
    lineHeight: 20,
  },
  row: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: 12,
  },
  rowText: {
    flex: 1,
  },
  settingTitle: {
    color: '#F9FAFB',
    fontSize: 16,
    fontWeight: '700',
    marginBottom: 4,
  },
  queueCount: {
    color: '#F9FAFB',
    fontSize: 34,
    fontWeight: '900',
    marginBottom: 2,
  },
  logoutButton: {
    marginTop: 'auto',
    backgroundColor: '#1F2937',
    borderRadius: 8,
    paddingVertical: 16,
    alignItems: 'center',
    borderWidth: 1,
    borderColor: '#374151',
  },
  logoutButtonPressed: {
    backgroundColor: '#111827',
  },
  logoutText: {
    color: '#FCA5A5',
    fontSize: 14,
    fontWeight: '900',
    letterSpacing: 1,
  },
});
