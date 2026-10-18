/**
 * The signed-in guard's tabs: home, panic, history, settings. Panic is a tab
 * of its own, always one tap away, in the one colour reserved for it.
 */

import { Ionicons } from '@expo/vector-icons';
import { Redirect, Tabs } from 'expo-router';
import React from 'react';

import { useT } from '../../lib/i18n';
import { useAppSelector } from '../../lib/store';
import { size, usePalette } from '../../lib/theme';

export default function GuardLayout() {
  const { t } = useT();
  const p = usePalette();
  const status = useAppSelector((s) => s.auth.status);
  if (status === 'signedOut') return <Redirect href="/(auth)/login" />;

  return (
    <Tabs
      sceneContainerStyle={{ backgroundColor: p.canvas }}
      screenOptions={{
        headerShown: false,
        tabBarStyle: {
          backgroundColor: p.panel,
          borderTopColor: p.line,
          height: 64,
          paddingBottom: 8,
          paddingTop: 6,
        },
        tabBarActiveTintColor: p.ink,
        tabBarInactiveTintColor: p.inkMuted,
        tabBarLabelStyle: { fontSize: size.caption, fontWeight: '600' },
      }}
    >
      <Tabs.Screen
        name="index"
        options={{
          title: t('tabs.home'),
          tabBarIcon: ({ color }) => <Ionicons name="home-outline" size={24} color={color} />,
        }}
      />
      <Tabs.Screen
        name="panic"
        options={{
          title: t('tabs.panic'),
          tabBarActiveTintColor: p.critical,
          tabBarInactiveTintColor: p.critical,
          tabBarIcon: ({ color }) => <Ionicons name="alert-circle" size={26} color={color} />,
        }}
      />
      <Tabs.Screen
        name="history"
        options={{
          title: t('tabs.history'),
          tabBarIcon: ({ color }) => <Ionicons name="list-outline" size={24} color={color} />,
        }}
      />
      <Tabs.Screen
        name="settings"
        options={{
          title: t('tabs.settings'),
          tabBarIcon: ({ color }) => <Ionicons name="settings-outline" size={24} color={color} />,
        }}
      />
      <Tabs.Screen name="incident/[id]" options={{ href: null }} />
    </Tabs>
  );
}
