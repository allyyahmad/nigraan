/**
 * People the control room shared with every guard on duty (the lookout): for each, the whole-body
 * picture with the face blurred, and where the suspect trail last placed them, newest first.
 *
 * Shown only while the incident is open; the server stops sending it when the incident is
 * resolved or dismissed. A person of interest, not a finding of guilt, and the card says so.
 */

import React from 'react';
import { Image, StyleSheet, View } from 'react-native';

import type { Lookout } from '../lib/api';
import { ago, placeLine, useT } from '../lib/i18n';
import { size, usePalette } from '../lib/theme';
import { Card, Label, Txt } from './ui';

export function LookoutCard({ lookout }: { lookout: Lookout }) {
  const { t, tx } = useT();
  const p = usePalette();
  return (
    // The action edge, like the assignment the guard acts on: amber is a HIGH alert's colour,
    // and a lookout is a request to watch for someone, not an alert's priority.
    <Card accent={p.action}>
      <Label>{t('lookout.title')}</Label>
      <Txt size={18} weight="600">
        {tx(`class.${lookout.crime_class}`, lookout.crime_class)} ·{' '}
        {placeLine(lookout.camera_name, lookout.area)}
      </Txt>
      <Txt size={size.label} tone="muted">
        {t('lookout.note')}
      </Txt>
      {lookout.people.map((person, n) => (
        <View key={person.subject_sighting_id} style={styles.person}>
          {person.snapshot_url ? (
            <Image
              source={{ uri: person.snapshot_url }}
              style={[styles.picture, { backgroundColor: p.raised }]}
              resizeMode="contain"
              accessibilityLabel={`${t('lookout.person')} ${n + 1}`}
            />
          ) : (
            <View style={[styles.picture, { backgroundColor: p.raised }]} />
          )}
          <View style={{ flex: 1, gap: 4 }}>
            {lookout.people.length > 1 ? (
              <Txt weight="600">
                {t('lookout.person')} {n + 1}
              </Txt>
            ) : null}
            <Txt size={size.label} tone="muted">
              {t('lookout.lastSeen')}
            </Txt>
            {person.last_seen ? (
              <>
                <Txt size={18} weight="700">
                  {placeLine(person.last_seen.camera_name, person.last_seen.area)}
                </Txt>
                <Txt size={size.label} tone="muted">
                  {ago(t, person.last_seen.last_seen)}
                  {person.last_seen.confirmed ? '' : ` · ${t('lookout.possible')}`}
                </Txt>
              </>
            ) : (
              <Txt size={size.label}>{t('lookout.notYet')}</Txt>
            )}
            {person.places.slice(1).map((place) => (
              <Txt key={`${place.camera_name}-${place.last_seen}`} size={size.label} tone="muted">
                {place.camera_name} · {ago(t, place.last_seen)}
              </Txt>
            ))}
          </View>
        </View>
      ))}
    </Card>
  );
}

const styles = StyleSheet.create({
  person: { flexDirection: 'row', gap: 12, alignItems: 'flex-start', marginTop: 8 },
  picture: { width: 72, height: 144, borderRadius: 6 },
});
