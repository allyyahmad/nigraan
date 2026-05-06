/**
 * HomeScreen — guard's primary view.
 *
 * Shows:
 *  - Guard name, badge, notification bell
 *  - DutyToggle (OFF DUTY / ON DUTY / ON SCENE)
 *  - Active assignment card (first DISPATCHED or ACKNOWLEDGED incident)
 *  - Last 5 incidents list
 */

import React, { useCallback, useEffect } from 'react';
import {
  View,
  Text,
  StyleSheet,
  ScrollView,
  RefreshControl,
  Pressable,
  Alert,
} from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { useRouter } from 'expo-router';
import { useAppDispatch, useAppSelector } from '../../lib/store';
import {
  selectUser,
  selectDutyStatus,
  setDutyStatus,
} from '../../lib/authSlice';
import { cacheIncidents } from '../../lib/incidentSlice';
import {
  useGetMyIncidentsQuery,
  useUpdateDutyStatusMutation,
} from '../../lib/api';
import { DutyToggle } from '../../components/DutyToggle';
import { IncidentCard } from '../../components/IncidentCard';
import { PriorityBadge } from '../../components/PriorityBadge';
import type { DutyStatus, Incident } from '../../types';

const ACTIVE_STATUSES = new Set(['DISPATCHED', 'ACKNOWLEDGED', 'ON_SCENE']);

export default function HomeScreen() {
  const router = useRouter();
  const dispatch = useAppDispatch();
  const user = useAppSelector(selectUser);
  const dutyStatus = useAppSelector(selectDutyStatus);

  const {
    data: incidents = [],
    isLoading,
    refetch,
    isFetching,
  } = useGetMyIncidentsQuery();

  const [updateDutyStatus, { isLoading: isDutyUpdating }] =
    useUpdateDutyStatusMutation();

  // Cache incidents for offline use
  useEffect(() => {
    if (incidents.length > 0) {
      dispatch(cacheIncidents(incidents));
    }
  }, [incidents, dispatch]);

  const handleDutyChange = useCallback(
    async (newStatus: DutyStatus) => {
      if (!user) return;
      try {
        await updateDutyStatus({
          guard_id: user.user_id,
          status: newStatus,
          ts: new Date().toISOString(),
        }).unwrap();
        dispatch(setDutyStatus(newStatus));
      } catch {
        Alert.alert('Error', 'Failed to update duty status. Try again.');
      }
    },
    [user, updateDutyStatus, dispatch],
  );

  // Active assignment = first incident in an active status (priority ordered)
  const activeIncident: Incident | undefined = incidents.find((i) =>
    ACTIVE_STATUSES.has(i.status),
  );

  // Last 5 incidents for the list
  const recentIncidents = [...incidents]
    .sort(
      (a, b) =>
        new Date(b.detection_time).getTime() -
        new Date(a.detection_time).getTime(),
    )
    .slice(0, 5);

  return (
    <SafeAreaView style={styles.safe} edges={['top']}>
      <ScrollView
        style={styles.scroll}
        contentContainerStyle={styles.content}
        refreshControl={
          <RefreshControl
            refreshing={isFetching}
            onRefresh={refetch}
            tintColor="#DC2626"
            colors={['#DC2626']}
          />
        }
      >
        {/* Header */}
        <View style={styles.header}>
          <View>
            <Text style={styles.greeting}>
              {user?.full_name ?? 'Guard'}
            </Text>
            {user?.badge && (
              <Text style={styles.badge}>Badge #{user.badge}</Text>
            )}
          </View>
          <Pressable
            style={styles.bellBtn}
            onPress={() =>
              Alert.alert('Notifications', 'No new notifications.')
            }
            accessibilityLabel="Notifications"
            accessibilityRole="button"
          >
            <Text style={styles.bell}>🔔</Text>
          </Pressable>
        </View>

        {/* Duty toggle */}
        <Text style={styles.sectionLabel}>DUTY STATUS</Text>
        <DutyToggle
          current={dutyStatus}
          onSelect={handleDutyChange}
          disabled={isDutyUpdating}
        />

        {/* Active assignment card */}
        {activeIncident && (
          <>
            <Text style={styles.sectionLabel}>ACTIVE ASSIGNMENT</Text>
            <Pressable
              style={styles.activeCard}
              onPress={() =>
                router.push({
                  pathname: '/incident/[id]',
                  params: { id: activeIncident.incident_id },
                })
              }
              accessibilityRole="button"
              accessibilityLabel={`Active incident: ${activeIncident.crime_class}`}
            >
              <View style={styles.activeCardHeader}>
                <Text style={styles.activeCrime}>
                  {activeIncident.crime_class.toUpperCase()}
                </Text>
                <PriorityBadge priority={activeIncident.priority} />
              </View>
              <Text style={styles.activeLocation} numberOfLines={2}>
                {activeIncident.location_label ?? activeIncident.camera_id}
              </Text>
              <View style={styles.activeFooter}>
                <View
                  style={[
                    styles.activeStatusPill,
                    activeIncident.status === 'DISPATCHED' && {
                      backgroundColor: '#78350F',
                    },
                    activeIncident.status === 'ACKNOWLEDGED' && {
                      backgroundColor: '#4C1D95',
                    },
                    activeIncident.status === 'ON_SCENE' && {
                      backgroundColor: '#7F1D1D',
                    },
                  ]}
                >
                  <Text style={styles.activeStatusText}>
                    {activeIncident.status.replace(/_/g, ' ')}
                  </Text>
                </View>
                <Text style={styles.activeTap}>Tap for details →</Text>
              </View>
            </Pressable>
          </>
        )}

        {/* Recent incidents */}
        <Text style={styles.sectionLabel}>RECENT INCIDENTS</Text>
        {isLoading ? (
          <Text style={styles.loadingText}>Loading incidents…</Text>
        ) : recentIncidents.length === 0 ? (
          <Text style={styles.emptyText}>No incidents assigned.</Text>
        ) : (
          recentIncidents.map((inc) => (
            <IncidentCard key={inc.incident_id} incident={inc} />
          ))
        )}
      </ScrollView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  safe: {
    flex: 1,
    backgroundColor: '#0A0A0F',
  },
  scroll: {
    flex: 1,
  },
  content: {
    padding: 16,
    paddingBottom: 32,
  },
  header: {
    flexDirection: 'row',
    alignItems: 'flex-start',
    justifyContent: 'space-between',
    marginBottom: 24,
  },
  greeting: {
    color: '#F9FAFB',
    fontSize: 22,
    fontWeight: '700',
  },
  badge: {
    color: '#6B7280',
    fontSize: 13,
    marginTop: 2,
  },
  bellBtn: {
    width: 44,
    height: 44,
    alignItems: 'center',
    justifyContent: 'center',
  },
  bell: {
    fontSize: 24,
  },
  sectionLabel: {
    color: '#6B7280',
    fontSize: 11,
    fontWeight: '700',
    letterSpacing: 1.5,
    marginTop: 24,
    marginBottom: 10,
  },
  activeCard: {
    backgroundColor: '#111827',
    borderRadius: 10,
    padding: 16,
    borderWidth: 1,
    borderColor: '#374151',
  },
  activeCardHeader: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    marginBottom: 8,
  },
  activeCrime: {
    color: '#F9FAFB',
    fontSize: 20,
    fontWeight: '900',
    letterSpacing: 1,
  },
  activeLocation: {
    color: '#9CA3AF',
    fontSize: 14,
    marginBottom: 12,
    lineHeight: 20,
  },
  activeFooter: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
  },
  activeStatusPill: {
    backgroundColor: '#1F2937',
    borderRadius: 4,
    paddingHorizontal: 10,
    paddingVertical: 4,
  },
  activeStatusText: {
    color: '#F9FAFB',
    fontSize: 12,
    fontWeight: '700',
    letterSpacing: 0.5,
  },
  activeTap: {
    color: '#DC2626',
    fontSize: 13,
    fontWeight: '600',
  },
  loadingText: {
    color: '#4B5563',
    textAlign: 'center',
    marginTop: 20,
    fontSize: 14,
  },
  emptyText: {
    color: '#4B5563',
    textAlign: 'center',
    marginTop: 20,
    fontSize: 14,
  },
});
