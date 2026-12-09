/**
 * A new assignment, over whatever screen is showing (FR-M06-12; F3, scene 5).
 * The phone has already buzzed; this says what and where, and opens it.
 *
 * Edged and headed in the assignment's own priority colour: red only for a
 * CRITICAL, as everywhere else. A HIGH in red read as an emergency it was not.
 */

import { Ionicons } from '@expo/vector-icons';
import { useRouter } from 'expo-router';
import React from 'react';
import { StyleSheet, View } from 'react-native';

import { useAssignmentsQuery } from '../lib/api';
import { placeLine, useT, whatOf } from '../lib/i18n';
import { clearArrival, useArrival } from '../lib/realtime';
import { priorityColour, size, tint, usePalette } from '../lib/theme';
import { Button, PriorityTag, Txt } from './ui';

export function ArrivalAlert() {
  const arrival = useArrival();
  const router = useRouter();
  const { t, tx } = useT();
  const p = usePalette();
  const { data } = useAssignmentsQuery({ activeOnly: true });
  if (!arrival) return null;
  const place = data?.find((a) => a.incident_id === arrival.incident_id);
  const colour = priorityColour(p, arrival.priority);

  return (
    <View
      style={[StyleSheet.absoluteFill, styles.scrim, { backgroundColor: tint(p.video, 0.6) }]}
      accessibilityViewIsModal
    >
      <View
        accessibilityRole="alert"
        testID="arrival"
        style={[styles.sheet, { backgroundColor: p.panel, borderColor: colour }]}
      >
        <View style={styles.head}>
          <View style={[styles.bell, { backgroundColor: tint(colour, 0.16) }]}>
            <Ionicons name="notifications" size={20} color={colour} />
          </View>
          <Txt size={size.label} weight="700" style={{ color: colour, flex: 1 }}>
            {t('assigned.title')}
          </Txt>
          <PriorityTag priority={arrival.priority} />
        </View>
        <Txt size={size.display} weight="700">
          {whatOf(tx, { crime_class: arrival.crime_class, source: place?.source ?? arrival.source ?? '' })}
        </Txt>
        {place?.camera_name || arrival.camera_name ? (
          <View style={styles.place}>
            <Ionicons name="location-outline" size={18} color={p.inkMuted} />
            <Txt size={17} style={{ flexShrink: 1 }}>
              {place?.camera_name ? placeLine(place.camera_name, place.camera_area) : arrival.camera_name}
            </Txt>
          </View>
        ) : null}
        <Button
          label={t('home.open')}
          variant="primary"
          big
          icon="navigate-circle-outline"
          onPress={() => {
            clearArrival();
            router.push({ pathname: '/incident/[id]', params: { id: arrival.incident_id } });
          }}
        />
        {/* A guard busy on one assignment sets the next aside; it stays on the home list. */}
        <Button label={t('arrival.later')} variant="quiet" onPress={clearArrival} />
      </View>
    </View>
  );
}

const styles = StyleSheet.create({
  scrim: { zIndex: 10, justifyContent: 'flex-end' },
  sheet: {
    margin: size.gutter,
    padding: 20,
    gap: 12,
    borderWidth: 2,
    borderRadius: 20,
    maxWidth: 560,
    width: '100%',
    alignSelf: 'center',
  },
  head: { flexDirection: 'row', alignItems: 'center', gap: 10 },
  bell: { width: 36, height: 36, borderRadius: 18, alignItems: 'center', justifyContent: 'center' },
  place: { flexDirection: 'row', alignItems: 'center', gap: 8 },
});
