/**
 * IncidentCard — summary card used in HomeScreen's last-5 incidents list.
 *
 * Touch target is at minimum 72px tall (NFR-USA-4 requires ≥ 44px).
 * Tapping navigates to IncidentDetailScreen.
 */

import React from 'react';
import { View, Text, StyleSheet, Pressable } from 'react-native';
import { useRouter } from 'expo-router';
import type { Incident } from '../types';
import { PriorityBadge } from './PriorityBadge';

const STATUS_COLOR: Record<string, string> = {
  DETECTED: '#6B7280',
  PENDING_VERIFICATION: '#6B7280',
  VERIFIED: '#3B82F6',
  DISPATCHED: '#F59E0B',
  ACKNOWLEDGED: '#8B5CF6',
  ON_SCENE: '#EF4444',
  RESOLVED: '#22C55E',
  DISMISSED: '#4B5563',
};

const CRIME_ICON: Record<string, string> = {
  Fighting: '👊',
  Assault: '⚠️',
  Robbery: '🔫',
  Shooting: '💥',
  Intrusion: '🚨',
};

interface IncidentCardProps {
  incident: Incident;
}

export function IncidentCard({ incident }: IncidentCardProps) {
  const router = useRouter();
  const statusColor = STATUS_COLOR[incident.status] ?? '#6B7280';
  const icon = CRIME_ICON[incident.crime_class] ?? '⚠️';

  const detectionDate = new Date(incident.detection_time);
  const timeLabel = detectionDate.toLocaleTimeString([], {
    hour: '2-digit',
    minute: '2-digit',
  });

  return (
    <Pressable
      style={({ pressed }) => [styles.card, pressed && styles.cardPressed]}
      onPress={() =>
        router.push({
          pathname: '/incident/[id]',
          params: { id: incident.incident_id },
        })
      }
      accessibilityRole="button"
      accessibilityLabel={`${incident.crime_class} incident, ${incident.priority} priority, status ${incident.status}`}
    >
      {/* Left accent bar keyed to priority */}
      <View
        style={[
          styles.accentBar,
          {
            backgroundColor:
              incident.priority === 'CRITICAL'
                ? '#DC2626'
                : incident.priority === 'HIGH'
                  ? '#EA580C'
                  : incident.priority === 'MEDIUM'
                    ? '#CA8A04'
                    : '#16A34A',
          },
        ]}
      />

      <View style={styles.body}>
        <View style={styles.header}>
          <Text style={styles.icon}>{icon}</Text>
          <Text style={styles.crimeClass}>{incident.crime_class.toUpperCase()}</Text>
          <PriorityBadge priority={incident.priority} size="sm" />
        </View>

        <Text style={styles.location} numberOfLines={1}>
          {incident.location_label ?? incident.camera_id}
        </Text>

        <View style={styles.footer}>
          <View style={[styles.statusDot, { backgroundColor: statusColor }]} />
          <Text style={[styles.statusText, { color: statusColor }]}>
            {incident.status.replace(/_/g, ' ')}
          </Text>
          <Text style={styles.time}>{timeLabel}</Text>
        </View>
      </View>
    </Pressable>
  );
}

const styles = StyleSheet.create({
  card: {
    flexDirection: 'row',
    backgroundColor: '#111827',
    borderRadius: 8,
    marginBottom: 10,
    overflow: 'hidden',
    minHeight: 80,
  },
  cardPressed: {
    opacity: 0.75,
  },
  accentBar: {
    width: 4,
  },
  body: {
    flex: 1,
    paddingHorizontal: 14,
    paddingVertical: 12,
    justifyContent: 'space-between',
  },
  header: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 8,
    marginBottom: 4,
  },
  icon: {
    fontSize: 18,
  },
  crimeClass: {
    flex: 1,
    color: '#F9FAFB',
    fontSize: 15,
    fontWeight: '700',
    letterSpacing: 0.5,
  },
  location: {
    color: '#9CA3AF',
    fontSize: 13,
    marginBottom: 6,
  },
  footer: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 6,
  },
  statusDot: {
    width: 8,
    height: 8,
    borderRadius: 4,
  },
  statusText: {
    flex: 1,
    fontSize: 12,
    fontWeight: '600',
    letterSpacing: 0.3,
  },
  time: {
    color: '#6B7280',
    fontSize: 12,
  },
});
