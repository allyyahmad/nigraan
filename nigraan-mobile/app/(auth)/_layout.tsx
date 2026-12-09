import { Redirect, Stack } from 'expo-router';
import React from 'react';

import { useAppSelector } from '../../lib/store';
import { usePalette } from '../../lib/theme';

export default function AuthLayout() {
  const p = usePalette();
  const status = useAppSelector((s) => s.auth.status);
  if (status === 'signedIn') return <Redirect href="/(guard)/(tabs)" />;
  return <Stack screenOptions={{ headerShown: false, contentStyle: { backgroundColor: p.canvas } }} />;
}
