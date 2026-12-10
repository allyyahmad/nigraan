import { Ionicons } from '@expo/vector-icons';
import { useRouter } from 'expo-router';
import React from 'react';
import { Pressable, StyleSheet, View } from 'react-native';

import { ago, useT, whatOf } from '../lib/i18n';
import { priorityColour, size, usePalette } from '../lib/theme';
import type { Assignment } from '../types';
import { PriorityTag, Txt } from './ui';

const OPEN = new Set(['DISPATCHED', 'ACKNOWLEDGED', 'ON_SCENE']);

/**
 * One assignment in a list: what, where, its state, how long ago, on a small
 * card edged in its priority's colour. A closed one is quieter than an open
 * one, so the eye goes to what still needs the guard.
 */
export function AssignmentRow({ a }: { a: Assignment }) {
  const router = useRouter();
  const { t, tx, rtl } = useT();
  const p = usePalette();
  const what = whatOf(tx, a);
  const where = a.camera_name ?? '';
  const open = OPEN.has(a.status);
  return (
    <Pressable
      onPress={() => router.push({ pathname: '/incident/[id]', params: { id: a.incident_id } })}
      accessibilityRole="button"
      accessibilityLabel={`${what}, ${where}, ${tx(`status.${a.status}`, a.status)}`}
      style={({ pressed }) => [
        styles.row,
        {
          backgroundColor: pressed ? p.raised : p.panel,
          borderColor: p.line,
          borderStartColor: open ? priorityColour(p, a.priority) : p.line,
        },
      ]}
    >
      <View style={{ flex: 1, gap: 3 }}>
        <View style={styles.line}>
          <Txt weight="700" style={{ flexShrink: 1 }} tone={open ? 'ink' : 'muted'}>
            {what}
          </Txt>
          <PriorityTag priority={a.priority} />
        </View>
        <Txt size={size.label} tone="muted" numberOfLines={1}>
          {where}
          {where ? ' · ' : ''}
          {tx(`status.${a.status}`, a.status)}
        </Txt>
        <Txt size={size.caption} tone="muted">
          {ago(t, a.detection_time)}
        </Txt>
      </View>
      <Ionicons name={rtl ? 'chevron-back' : 'chevron-forward'} size={20} color={p.inkMuted} />
    </Pressable>
  );
}

const styles = StyleSheet.create({
  row: {
    minHeight: size.touch + 20,
    borderWidth: 1,
    borderStartWidth: 4,
    borderRadius: size.radius + 2,
    paddingVertical: 12,
    paddingHorizontal: 14,
    flexDirection: 'row',
    alignItems: 'center',
    gap: 12,
  },
  line: { flexDirection: 'row', alignItems: 'center', gap: 8, flexWrap: 'wrap' },
});
