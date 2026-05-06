/**
 * StatusButton — large action button for IncidentDetailScreen.
 *
 * Used for the 3 guard-facing transitions:
 *   DISPATCHED  → "EN ROUTE / ACKNOWLEDGE"
 *   ACKNOWLEDGED → "MARK ON SCENE"
 *   ON_SCENE    → "RESOLVE"
 *
 * Touch target is at minimum 56px tall (NFR-USA-4 requires ≥ 44px).
 * Shows a loading spinner while the API call is in-flight.
 */

import React from 'react';
import {
  Pressable,
  Text,
  ActivityIndicator,
  StyleSheet,
  View,
} from 'react-native';

interface StatusButtonProps {
  label: string;
  onPress: () => void;
  loading?: boolean;
  disabled?: boolean;
  variant?: 'primary' | 'danger' | 'success' | 'muted';
}

const VARIANT_COLORS: Record<
  NonNullable<StatusButtonProps['variant']>,
  { bg: string; text: string; border: string }
> = {
  primary: { bg: '#2563EB', text: '#FFFFFF', border: '#3B82F6' },
  danger: { bg: '#DC2626', text: '#FFFFFF', border: '#EF4444' },
  success: { bg: '#16A34A', text: '#FFFFFF', border: '#22C55E' },
  muted: { bg: '#374151', text: '#D1D5DB', border: '#4B5563' },
};

export function StatusButton({
  label,
  onPress,
  loading = false,
  disabled = false,
  variant = 'primary',
}: StatusButtonProps) {
  const colors = VARIANT_COLORS[variant];
  const isDisabled = disabled || loading;

  return (
    <Pressable
      style={({ pressed }) => [
        styles.button,
        {
          backgroundColor: colors.bg,
          borderColor: colors.border,
        },
        pressed && !isDisabled && styles.buttonPressed,
        isDisabled && styles.buttonDisabled,
      ]}
      onPress={onPress}
      disabled={isDisabled}
      accessibilityRole="button"
      accessibilityState={{ disabled: isDisabled, busy: loading }}
      accessibilityLabel={label}
    >
      <View style={styles.inner}>
        {loading ? (
          <ActivityIndicator color={colors.text} size="small" />
        ) : (
          <Text style={[styles.label, { color: colors.text }]}>{label}</Text>
        )}
      </View>
    </Pressable>
  );
}

const styles = StyleSheet.create({
  button: {
    borderRadius: 10,
    borderWidth: 1.5,
    minHeight: 56,
    justifyContent: 'center',
    alignItems: 'center',
    paddingHorizontal: 20,
  },
  buttonPressed: {
    opacity: 0.8,
    transform: [{ scale: 0.98 }],
  },
  buttonDisabled: {
    opacity: 0.4,
  },
  inner: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 10,
  },
  label: {
    fontSize: 16,
    fontWeight: '700',
    letterSpacing: 0.5,
  },
});
