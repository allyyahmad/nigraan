/**
 * The place, where there is no native map (the browser build used for
 * testing), or no position: the coordinates, plainly. The native build draws
 * a map (`IncidentMap.native.tsx`) and falls back to this.
 */

import React from 'react';
import { View } from 'react-native';

import { usePalette } from '../lib/theme';
import { Txt } from './ui';

interface Props {
  latitude?: number;
  longitude?: number;
  title: string;
  description?: string;
}

export function PlainPlace({ latitude, longitude, description }: Props) {
  const p = usePalette();
  const known = typeof latitude === 'number' && typeof longitude === 'number';
  return (
    <View
      style={{ flex: 1, backgroundColor: p.raised, alignItems: 'center', justifyContent: 'center', gap: 4 }}
    >
      <Txt weight="600">{description ?? ''}</Txt>
      <Txt tone="muted">{known ? `${latitude!.toFixed(5)}, ${longitude!.toFixed(5)}` : '—'}</Txt>
    </View>
  );
}
