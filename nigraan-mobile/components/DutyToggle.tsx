/**
 * DutyToggle — 3-state selector for guard duty status.
 *
 * Renders three large pressable segments: OFF DUTY | ON DUTY | ON SCENE
 * Touch targets are 48px+ tall (NFR-USA-4).
 * Fires onSelect with the new DutyStatus.
 */

import React from 'react';
import { View, Text, StyleSheet, Pressable } from 'react-native';
import type { DutyStatus } from '../types';

interface DutyToggleProps {
  current: DutyStatus;
  onSelect: (status: DutyStatus) => void;
  disabled?: boolean;
}

const SEGMENTS: { value: DutyStatus; label: string; activeColor: string }[] = [
  { value: 'OFF_DUTY', label: 'OFF DUTY', activeColor: '#4B5563' },
  { value: 'ON_DUTY', label: 'ON DUTY', activeColor: '#16A34A' },
  { value: 'ON_SCENE', label: 'ON SCENE', activeColor: '#DC2626' },
];

export function DutyToggle({ current, onSelect, disabled = false }: DutyToggleProps) {
  return (
    <View style={styles.container}>
      {SEGMENTS.map((seg, idx) => {
        const isActive = current === seg.value;
        return (
          <Pressable
            key={seg.value}
            style={({ pressed }) => [
              styles.segment,
              idx === 0 && styles.segmentFirst,
              idx === SEGMENTS.length - 1 && styles.segmentLast,
              isActive && { backgroundColor: seg.activeColor },
              !isActive && styles.segmentInactive,
              pressed && !disabled && styles.segmentPressed,
              disabled && styles.segmentDisabled,
            ]}
            onPress={() => !disabled && onSelect(seg.value)}
            accessibilityRole="button"
            accessibilityState={{ selected: isActive, disabled }}
            accessibilityLabel={`Set duty status to ${seg.label}`}
          >
            <Text
              style={[
                styles.segmentLabel,
                isActive && styles.segmentLabelActive,
                !isActive && styles.segmentLabelInactive,
              ]}
            >
              {seg.label}
            </Text>
          </Pressable>
        );
      })}
    </View>
  );
}

const styles = StyleSheet.create({
  container: {
    flexDirection: 'row',
    borderRadius: 8,
    overflow: 'hidden',
    borderWidth: 1,
    borderColor: '#374151',
  },
  segment: {
    flex: 1,
    alignItems: 'center',
    justifyContent: 'center',
    paddingVertical: 14,
    minHeight: 48,
  },
  segmentFirst: {
    borderTopLeftRadius: 7,
    borderBottomLeftRadius: 7,
  },
  segmentLast: {
    borderTopRightRadius: 7,
    borderBottomRightRadius: 7,
  },
  segmentInactive: {
    backgroundColor: '#1F2937',
  },
  segmentPressed: {
    opacity: 0.7,
  },
  segmentDisabled: {
    opacity: 0.4,
  },
  segmentLabel: {
    fontSize: 12,
    fontWeight: '700',
    letterSpacing: 0.8,
  },
  segmentLabelActive: {
    color: '#FFFFFF',
  },
  segmentLabelInactive: {
    color: '#6B7280',
  },
});
