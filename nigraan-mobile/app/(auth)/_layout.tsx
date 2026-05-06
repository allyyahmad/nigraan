/**
 * Auth group layout — unauthenticated screens (login only for 30% milestone).
 */

import React from 'react';
import { Stack } from 'expo-router';

export default function AuthLayout() {
  return (
    <Stack
      screenOptions={{
        headerShown: false,
        contentStyle: { backgroundColor: '#0A0A0F' },
        animation: 'fade',
      }}
    />
  );
}
