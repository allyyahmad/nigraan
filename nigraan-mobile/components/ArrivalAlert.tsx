/**
 * A new assignment, over whatever screen is showing (FR-M06-12; F3, scene 5).
 * The phone has already buzzed; this says what and where, and opens it.
 */

import { useRouter } from 'expo-router';
import React from 'react';
import { StyleSheet, View } from 'react-native';

import { placeLine, useT } from '../lib/i18n';
import { clearArrival, useArrival } from '../lib/realtime';
import { useAssignmentsQuery } from '../lib/api';
import { size, usePalette } from '../lib/theme';
import { Button, PriorityTag, Txt } from './ui';

export function ArrivalAlert() {
  const arrival = useArrival();
  const router = useRouter();
  const { t, tx } = useT();
  const p = usePalette();
  const { data } = useAssignmentsQuery({ activeOnly: true });
  if (!arrival) return null;
  const place = data?.find((a) => a.incident_id === arrival.incident_id);

  return (
    <View
      style={[StyleSheet.absoluteFill, styles.scrim, { backgroundColor: `${p.video}99` }]}
      accessibilityViewIsModal
    >
      <View
        accessibilityRole="alert"
        testID="arrival"
        style={[styles.sheet, { backgroundColor: p.raised, borderColor: p.critical }]}
      >
        <Txt size={size.label} weight="700" tone="critical">
          {t('assigned.title')}
        </Txt>
        <Txt size={size.display} weight="700">
          {tx(`class.${arrival.crime_class}`, arrival.crime_class)}
        </Txt>
        <PriorityTag priority={arrival.priority} />
        {place?.camera_name ? <Txt size={18}>{placeLine(place.camera_name, place.camera_area)}</Txt> : null}
        <Button
          label={t('home.open')}
          variant="primary"
          big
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
  sheet: { margin: size.gutter, padding: 20, gap: 12, borderWidth: 2, borderRadius: size.radius },
});
