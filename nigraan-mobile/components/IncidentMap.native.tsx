import React from 'react';
import MapView, { Marker, PROVIDER_DEFAULT } from 'react-native-maps';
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

  if (!hasCoords) {
    return (
      <View style={styles.placeholder}>
        <Text style={styles.placeholderTitle}>Map unavailable</Text>
        <Text style={styles.placeholderText}>No GPS data was attached.</Text>
      </View>
    );
  }

  return (
    <MapView
      style={styles.map}
      provider={PROVIDER_DEFAULT}
      initialRegion={{
        latitude,
        longitude,
        latitudeDelta: 0.004,
        longitudeDelta: 0.004,
      }}
      scrollEnabled={false}
      zoomEnabled={false}
      pitchEnabled={false}
      rotateEnabled={false}
      userInterfaceStyle="dark"
    >
      <Marker
        coordinate={{ latitude, longitude }}
        title={title}
        description={description}
        pinColor="#DC2626"
      />
    </MapView>
  );
}

const styles = StyleSheet.create({
  map: {
    flex: 1,
  },
  placeholder: {
    flex: 1,
    backgroundColor: '#111827',
    alignItems: 'center',
    justifyContent: 'center',
    padding: 18,
  },
  placeholderTitle: {
    color: '#F9FAFB',
    fontSize: 15,
    fontWeight: '800',
    marginBottom: 4,
  },
  placeholderText: {
    color: '#6B7280',
    fontSize: 13,
    textAlign: 'center',
  },
});
