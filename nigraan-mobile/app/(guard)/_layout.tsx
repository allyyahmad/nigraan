/**
 * The signed-in guard's screens: the four tabs, and an assignment opened over
 * them as a page of its own, with a back arrow and no tab bar beneath. As a
 * hidden tab it kept the bar with no tab lit, and Back depended on history.
 */

import { Redirect, Stack } from 'expo-router';
import React from 'react';

import { useAppSelector } from '../../lib/store';
import { usePalette } from '../../lib/theme';

export default function GuardLayout() {
  const p = usePalette();
  const status = useAppSelector((s) => s.auth.status);
  if (status === 'signedOut') return <Redirect href="/(auth)/login" />;

  return (
    <Stack screenOptions={{ headerShown: false, contentStyle: { backgroundColor: p.canvas } }}>
      <Stack.Screen name="(tabs)" />
      <Stack.Screen name="incident/[id]" options={{ animation: 'slide_from_right' }} />
    </Stack>
  );
}
