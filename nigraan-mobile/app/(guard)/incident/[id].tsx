/**
 * IncidentDetailScreen — full detail view for a single dispatched incident.
 *
 * Layout (top → bottom):
 *  1. Crime type header — LARGE text, priority badge, weapon indicator
 *  2. Incident map panel (native MapView, web-safe fallback)
 *  3. Suspect description block
 *  4. Location label + detection time
 *  5. Three large status action buttons (guard-facing transitions only)
 *
 * State machine (guard subset, FR-M06-02):
 *   DISPATCHED  → EN ROUTE / ACKNOWLEDGE  → ACKNOWLEDGED
 *   ACKNOWLEDGED → MARK ON SCENE          → ON_SCENE
 *   ON_SCENE    → RESOLVE                 → RESOLVED
 */

import React, { useCallback } from 'react';
import { View, Text, StyleSheet, ScrollView, Alert, Pressable } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { useLocalSearchParams, useRouter } from 'expo-router';
import { useAppDispatch, useAppSelector } from '../../../lib/store';
import { useGetIncidentQuery, useTransitionIncidentMutation } from '../../../lib/api';
import {
  applyOptimisticTransition,
  clearOptimisticTransition,
  selectEffectiveStatus,
  nextGuardStatus,
} from '../../../lib/incidentSlice';
import { selectUser } from '../../../lib/authSlice';
import { PriorityBadge } from '../../../components/PriorityBadge';
import { StatusButton } from '../../../components/StatusButton';
import { IncidentMap } from '../../../components/IncidentMap';
import type { IncidentStatus } from '../../../types';
import { enqueue } from '../../../lib/offlineQueue';
import { newActionId } from '../../../lib/actionId';

// Button config keyed on the current status the guard sees
const ACTION_CONFIG: Record<
  IncidentStatus,
  { label: string; variant: 'primary' | 'danger' | 'success' | 'muted' } | null
> = {
  DISPATCHED: { label: 'EN ROUTE — ACKNOWLEDGE', variant: 'primary' },
  ACKNOWLEDGED: { label: 'MARK ON SCENE', variant: 'danger' },
  ON_SCENE: { label: 'RESOLVE INCIDENT', variant: 'success' },
  DETECTED: null,
  PENDING_VERIFICATION: null,
  VERIFIED: null,
  RESOLVED: null,
  DISMISSED: null,
};

const STATUS_DESCRIPTION: Record<IncidentStatus, string> = {
  DETECTED: 'Detected by AI — pending operator verification.',
  PENDING_VERIFICATION: 'Operator is reviewing this incident.',
  VERIFIED: 'Verified — awaiting dispatch decision.',
  DISPATCHED: 'You have been dispatched. Acknowledge to confirm.',
  ACKNOWLEDGED: 'Acknowledged. Proceed to scene and mark arrival.',
  ON_SCENE: 'You are on scene. Resolve when situation is contained.',
  RESOLVED: 'Incident resolved.',
  DISMISSED: 'Incident dismissed — false positive.',
};

export default function IncidentDetailScreen() {
  const router = useRouter();
  const dispatch = useAppDispatch();
  const { id } = useLocalSearchParams<{ id: string }>();
  const user = useAppSelector(selectUser);

  const { data: incident, isLoading } = useGetIncidentQuery(id ?? '', {
    skip: !id,
  });

  const [transitionIncident, { isLoading: isTransitioning }] = useTransitionIncidentMutation();

  // Effective status accounts for optimistic update pending server confirmation
  const effectiveStatus = useAppSelector((state) =>
    incident ? selectEffectiveStatus(state, incident.incident_id, incident.status) : 'DETECTED',
  );

  const actionConfig = ACTION_CONFIG[effectiveStatus];
  const nextStatus = nextGuardStatus(effectiveStatus);

  const handleTransition = useCallback(async () => {
    if (!incident || !user || !nextStatus) return;
    const { incident_id } = incident;
    // ONE id for this logical action — reused by the offline retry below so a
    // send that succeeded but whose response was lost cannot apply twice.
    const clientActionId = newActionId();
    // Optimistic update
    dispatch(applyOptimisticTransition({ id: incident_id, status: nextStatus }));
    try {
      // No `actor_id`: the server reads the actor from the bearer token. The
      // mock accepted one, which is why it was here.
      await transitionIncident({
        incident_id,
        new_status: nextStatus,
        client_action_id: clientActionId,
      }).unwrap();
      dispatch(clearOptimisticTransition(incident_id));
    } catch {
      // Rollback optimistic update
      dispatch(applyOptimisticTransition({ id: incident_id, status: effectiveStatus }));
      dispatch(clearOptimisticTransition(incident_id));
      // Enqueue for offline retry
      await enqueue('INCIDENT_TRANSITION', {
        incident_id,
        new_status: nextStatus,
        client_action_id: clientActionId,
      });
      Alert.alert('Offline', 'Update saved offline and will sync when connection is restored.');
    }
  }, [incident, user, nextStatus, effectiveStatus, transitionIncident, dispatch]);

  if (isLoading || !incident) {
    return (
      <SafeAreaView style={styles.safe} edges={['top']}>
        <View style={styles.loadingContainer}>
          <Text style={styles.loadingText}>{isLoading ? 'Loading incident…' : 'Incident not found.'}</Text>
        </View>
      </SafeAreaView>
    );
  }

  const detectionDate = new Date(incident.detection_time);
  const detectionLabel = detectionDate.toLocaleString([], {
    month: 'short',
    day: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  });

  return (
    <SafeAreaView style={styles.safe} edges={['top']}>
      {/* Back button */}
      <Pressable
        style={styles.backBtn}
        onPress={() => router.back()}
        accessibilityRole="button"
        accessibilityLabel="Go back"
        hitSlop={{ top: 8, bottom: 8, left: 8, right: 8 }}
      >
        <Text style={styles.backArrow}>←</Text>
        <Text style={styles.backText}>Back</Text>
      </Pressable>

      <ScrollView
        style={styles.scroll}
        contentContainerStyle={styles.content}
        showsVerticalScrollIndicator={false}
      >
        {/* ── 1. Crime type header ── */}
        <View style={styles.crimeHeader}>
          <Text style={styles.crimeType}>{incident.crime_class.toUpperCase()}</Text>
          <View style={styles.badgeRow}>
            <PriorityBadge priority={incident.priority} />
            {incident.weapon_signal && (
              <View style={styles.weaponBadge}>
                <Text style={styles.weaponText}>⚠️ WEAPON</Text>
              </View>
            )}
          </View>
          <Text style={styles.confidenceText}>AI confidence: {Math.round(incident.confidence * 100)}%</Text>
        </View>

        {/* ── 2. Embedded map ── */}
        <View style={styles.mapContainer}>
          <IncidentMap
            latitude={incident.location_lat}
            longitude={incident.location_lng}
            title={incident.crime_class}
            description={incident.location_label}
          />
        </View>

        {/* ── 3. Suspect description ── */}
        {incident.suspect_description && (
          <View style={styles.section}>
            <Text style={styles.sectionLabel}>SUSPECT DESCRIPTION</Text>
            <Text style={styles.suspectText}>{incident.suspect_description}</Text>
          </View>
        )}

        {/* ── 4. Location & time ── */}
        <View style={styles.section}>
          <Text style={styles.sectionLabel}>LOCATION</Text>
          <Text style={styles.locationText}>{incident.location_label ?? incident.camera_id}</Text>
          <Text style={styles.cameraId}>Camera: {incident.camera_id}</Text>
          <Text style={styles.detectionTime}>Detected: {detectionLabel}</Text>
        </View>

        {/* ── Current status ── */}
        <View style={styles.section}>
          <Text style={styles.sectionLabel}>CURRENT STATUS</Text>
          <Text style={styles.statusDescription}>{STATUS_DESCRIPTION[effectiveStatus]}</Text>
        </View>

        {/* ── 5. Status action buttons ── */}
        <View style={styles.actionsSection}>
          {actionConfig && nextStatus ? (
            <StatusButton
              label={actionConfig.label}
              variant={actionConfig.variant}
              onPress={handleTransition}
              loading={isTransitioning}
            />
          ) : (
            <View style={styles.noActionBox}>
              <Text style={styles.noActionText}>
                {effectiveStatus === 'RESOLVED'
                  ? 'Incident resolved — no further action required.'
                  : effectiveStatus === 'DISMISSED'
                    ? 'Incident was dismissed.'
                    : 'Waiting for dispatch…'}
              </Text>
            </View>
          )}
        </View>
      </ScrollView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  safe: {
    flex: 1,
    backgroundColor: '#0A0A0F',
  },
  loadingContainer: {
    flex: 1,
    alignItems: 'center',
    justifyContent: 'center',
  },
  loadingText: {
    color: '#6B7280',
    fontSize: 16,
  },
  backBtn: {
    flexDirection: 'row',
    alignItems: 'center',
    paddingHorizontal: 16,
    paddingVertical: 12,
    gap: 6,
  },
  backArrow: {
    color: '#DC2626',
    fontSize: 22,
    fontWeight: '700',
  },
  backText: {
    color: '#9CA3AF',
    fontSize: 16,
  },
  scroll: {
    flex: 1,
  },
  content: {
    paddingHorizontal: 16,
    paddingBottom: 40,
  },
  // Crime header
  crimeHeader: {
    marginBottom: 20,
  },
  crimeType: {
    color: '#F9FAFB',
    fontSize: 40,
    fontWeight: '900',
    letterSpacing: 2,
    lineHeight: 48,
    marginBottom: 10,
  },
  badgeRow: {
    flexDirection: 'row',
    gap: 10,
    alignItems: 'center',
    marginBottom: 8,
  },
  weaponBadge: {
    backgroundColor: '#7F1D1D',
    borderRadius: 4,
    paddingHorizontal: 10,
    paddingVertical: 4,
    borderWidth: 1,
    borderColor: '#DC2626',
  },
  weaponText: {
    color: '#FCA5A5',
    fontSize: 12,
    fontWeight: '700',
    letterSpacing: 0.5,
  },
  confidenceText: {
    color: '#6B7280',
    fontSize: 13,
  },
  // Map
  mapContainer: {
    borderRadius: 10,
    overflow: 'hidden',
    height: 200,
    marginBottom: 20,
    borderWidth: 1,
    borderColor: '#1F2937',
  },
  // Sections
  section: {
    marginBottom: 20,
  },
  sectionLabel: {
    color: '#6B7280',
    fontSize: 11,
    fontWeight: '700',
    letterSpacing: 1.5,
    marginBottom: 8,
  },
  suspectText: {
    color: '#D1D5DB',
    fontSize: 15,
    lineHeight: 22,
  },
  locationText: {
    color: '#F9FAFB',
    fontSize: 16,
    fontWeight: '600',
    marginBottom: 4,
  },
  cameraId: {
    color: '#6B7280',
    fontSize: 13,
    marginBottom: 2,
  },
  detectionTime: {
    color: '#6B7280',
    fontSize: 13,
  },
  statusDescription: {
    color: '#D1D5DB',
    fontSize: 15,
    lineHeight: 22,
  },
  // Actions
  actionsSection: {
    marginTop: 8,
    gap: 12,
  },
  noActionBox: {
    backgroundColor: '#111827',
    borderRadius: 8,
    padding: 18,
    borderWidth: 1,
    borderColor: '#1F2937',
  },
  noActionText: {
    color: '#6B7280',
    fontSize: 14,
    textAlign: 'center',
    lineHeight: 20,
  },
});
