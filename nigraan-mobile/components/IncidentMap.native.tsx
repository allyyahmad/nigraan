/**
 * The place on a map, on the phone. Still, so a scroll of the screen does not
 * pan it away. The camera's name and area above it carry the meaning; the map
 * shows the way there, and needs the platform's map tiles (on Android, a
 * Google Maps key in `app.json`), which an internet outage takes away.
 */

import React from 'react';
import { useColorScheme } from 'react-native';
import MapView, { Marker, PROVIDER_DEFAULT } from 'react-native-maps';

import { usePalette } from '../lib/theme';
import { PlainPlace as Plain } from './PlainPlace';

interface Props {
  latitude?: number;
  longitude?: number;
  title: string;
  description?: string;
}

export function IncidentMap(props: Props) {
  const p = usePalette();
  const scheme = useColorScheme();
  const { latitude, longitude, title, description } = props;
  if (typeof latitude !== 'number' || typeof longitude !== 'number') return <Plain {...props} />;
  return (
    <MapView
      style={{ flex: 1 }}
      provider={PROVIDER_DEFAULT}
      initialRegion={{ latitude, longitude, latitudeDelta: 0.004, longitudeDelta: 0.004 }}
      scrollEnabled={false}
      zoomEnabled={false}
      pitchEnabled={false}
      rotateEnabled={false}
      userInterfaceStyle={scheme === 'light' ? 'light' : 'dark'}
      showsUserLocation
    >
      <Marker
        coordinate={{ latitude, longitude }}
        title={title}
        description={description}
        pinColor={p.critical}
      />
    </MapView>
  );
}
