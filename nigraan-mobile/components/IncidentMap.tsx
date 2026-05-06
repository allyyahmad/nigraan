import React from 'react';
import { View, Text, StyleSheet } from 'react-native';

interface IncidentMapProps {
  latitude?: number;
  longitude?: number;
  title: string;
  description?: string;
}

export function IncidentMap({
  latitude,
  longitude,
  title,
  description,
}: IncidentMapProps) {
  const hasCoords =
    typeof latitude === 'number' && typeof longitude === 'number';

  return (
    <View style={styles.container}>
      <View style={styles.grid}>
        <View style={styles.pin} />
      </View>
      <View style={styles.overlay}>
        <Text style={styles.title}>{title}</Text>
        <Text style={styles.description}>
          {description ?? 'Incident location'}
        </Text>
        <Text style={styles.coords}>
          {hasCoords
            ? `${latitude!.toFixed(5)}, ${longitude!.toFixed(5)}`
            : 'No GPS data'}
        </Text>
      </View>
    </View>
  );
}

const styles = StyleSheet.create({
  container: {
    flex: 1,
    backgroundColor: '#111827',
  },
  grid: {
    flex: 1,
    opacity: 0.8,
    backgroundColor: '#0F172A',
    borderWidth: 1,
    borderColor: '#1F2937',
  },
  pin: {
    position: 'absolute',
    left: '50%',
    top: '45%',
    width: 18,
    height: 18,
    marginLeft: -9,
    marginTop: -9,
    borderRadius: 9,
    backgroundColor: '#DC2626',
    borderWidth: 3,
    borderColor: '#FCA5A5',
  },
  overlay: {
    position: 'absolute',
    left: 12,
    right: 12,
    bottom: 12,
    backgroundColor: 'rgba(10, 10, 15, 0.86)',
    borderRadius: 8,
    paddingHorizontal: 12,
    paddingVertical: 10,
    borderWidth: 1,
    borderColor: '#1F2937',
  },
  title: {
    color: '#F9FAFB',
    fontSize: 14,
    fontWeight: '800',
    marginBottom: 2,
  },
  description: {
    color: '#D1D5DB',
    fontSize: 12,
    marginBottom: 3,
  },
  coords: {
    color: '#6B7280',
    fontSize: 11,
    fontWeight: '700',
  },
});
