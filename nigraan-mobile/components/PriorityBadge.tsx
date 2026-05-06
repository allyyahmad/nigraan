/**
 * PriorityBadge — compact pill showing an incident's priority level.
 *
 * CRITICAL → red   HIGH → orange   MEDIUM → yellow   LOW → green
 * High-contrast for outdoor readability (NFR-USA-4).
 */

import React from 'react';
import { View, Text, StyleSheet } from 'react-native';
import type { Priority } from '../types';

interface PriorityBadgeProps {
  priority: Priority;
  size?: 'sm' | 'md';
}

const PRIORITY_CONFIG: Record<
  Priority,
  { bg: string; text: string; label: string }
> = {
  CRITICAL: { bg: '#DC2626', text: '#FFFFFF', label: 'CRITICAL' },
  HIGH: { bg: '#EA580C', text: '#FFFFFF', label: 'HIGH' },
  MEDIUM: { bg: '#CA8A04', text: '#FFFFFF', label: 'MEDIUM' },
  LOW: { bg: '#16A34A', text: '#FFFFFF', label: 'LOW' },
};

export function PriorityBadge({ priority, size = 'md' }: PriorityBadgeProps) {
  const config = PRIORITY_CONFIG[priority];
  const isSmall = size === 'sm';

  return (
    <View
      style={[
        styles.badge,
        { backgroundColor: config.bg },
        isSmall && styles.badgeSm,
      ]}
    >
      <Text
        style={[
          styles.label,
          { color: config.text },
          isSmall && styles.labelSm,
        ]}
      >
        {config.label}
      </Text>
    </View>
  );
}

const styles = StyleSheet.create({
  badge: {
    paddingHorizontal: 10,
    paddingVertical: 4,
    borderRadius: 4,
    alignSelf: 'flex-start',
  },
  badgeSm: {
    paddingHorizontal: 7,
    paddingVertical: 2,
  },
  label: {
    fontSize: 13,
    fontWeight: '700',
    letterSpacing: 0.8,
  },
  labelSm: {
    fontSize: 11,
  },
});
