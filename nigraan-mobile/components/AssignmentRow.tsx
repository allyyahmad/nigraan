import { useRouter } from 'expo-router';
import React from 'react';
import { Pressable, StyleSheet, View } from 'react-native';

import { ago, useT, whatOf } from '../lib/i18n';
import { size, usePalette } from '../lib/theme';
import type { Assignment } from '../types';
import { PriorityTag, Txt } from './ui';

/** One assignment in a list: what, where, its state, how long ago. */
export function AssignmentRow({ a }: { a: Assignment }) {
  const router = useRouter();
  const { t, tx } = useT();
  const p = usePalette();
  const what = whatOf(tx, a);
  const where = a.camera_name ?? '';
  return (
    <Pressable
      onPress={() => router.push({ pathname: '/incident/[id]', params: { id: a.incident_id } })}
      accessibilityRole="button"
      accessibilityLabel={`${what}, ${where}, ${tx(`status.${a.status}`, a.status)}`}
      style={({ pressed }) => [styles.row, { borderColor: p.line, opacity: pressed ? 0.75 : 1 }]}
    >
      <View style={{ flex: 1, gap: 2 }}>
        <Txt weight="600">{what}</Txt>
        <Txt size={size.label} tone="muted">
          {where}
          {where ? ' · ' : ''}
          {tx(`status.${a.status}`, a.status)}
        </Txt>
      </View>
      <View style={{ alignItems: 'flex-end', gap: 4 }}>
        <PriorityTag priority={a.priority} />
        <Txt size={size.caption} tone="muted">
          {ago(t, a.detection_time)}
        </Txt>
      </View>
    </Pressable>
  );
}

const styles = StyleSheet.create({
  row: {
    minHeight: size.touch + 16,
    borderBottomWidth: 1,
    paddingVertical: 10,
    flexDirection: 'row',
    alignItems: 'center',
    gap: 12,
  },
});
