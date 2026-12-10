/**
 * The guard's tabs: home, panic, history, settings. Panic is a tab of its
 * own, always one tap away, and the only red on the bar: its icon and word
 * are red whichever tab is open, and nothing else turns red with it.
 *
 * Home carries a count while an assignment waits to be accepted, so a guard
 * on another tab can see one has come in.
 */

import { Ionicons } from '@expo/vector-icons';
import { Tabs } from 'expo-router';
import React from 'react';
import { Pressable, Text, type PressableProps } from 'react-native';

import { useAssignmentsQuery } from '../../../lib/api';
import { useT } from '../../../lib/i18n';
import { size, usePalette } from '../../../lib/theme';

/** A tab, said to be one: the default button reads as a plain button. */
function TabButton(props: object) {
  return <Pressable {...(props as PressableProps)} accessibilityRole="tab" />;
}

export default function TabsLayout() {
  const { t } = useT();
  const p = usePalette();
  // The same query, and so the same cache, as the home screen's.
  const assignments = useAssignmentsQuery({ activeOnly: true }, { pollingInterval: 30_000 });
  const waiting = (assignments.data ?? []).filter((a) => a.status === 'DISPATCHED').length;

  return (
    <Tabs
      sceneContainerStyle={{ backgroundColor: p.canvas }}
      screenOptions={{
        headerShown: false,
        tabBarButton: TabButton,
        tabBarStyle: {
          backgroundColor: p.panel,
          borderTopColor: p.line,
          height: 66,
          paddingBottom: 10,
          paddingTop: 8,
        },
        tabBarActiveTintColor: p.action,
        tabBarInactiveTintColor: p.inkMuted,
        tabBarLabelStyle: { fontSize: size.caption, fontWeight: '600' },
      }}
    >
      <Tabs.Screen
        name="index"
        options={{
          title: t('tabs.home'),
          tabBarBadge: waiting > 0 ? waiting : undefined,
          tabBarBadgeStyle: { backgroundColor: p.action, color: p.onAction, fontWeight: '700' },
          tabBarIcon: ({ color, focused }) => (
            <Ionicons name={focused ? 'home' : 'home-outline'} size={24} color={color} />
          ),
        }}
      />
      <Tabs.Screen
        name="panic"
        options={{
          title: t('tabs.panic'),
          // Red whether or not it is open; set here, not as the screen's tint,
          // which the browser build applied to every tab while Panic was open.
          tabBarLabel: ({ focused }) => (
            <Text style={{ color: p.critical, fontSize: size.caption, fontWeight: focused ? '800' : '600' }}>
              {t('tabs.panic')}
            </Text>
          ),
          tabBarIcon: ({ focused }) => (
            <Ionicons name={focused ? 'alert-circle' : 'alert-circle-outline'} size={27} color={p.critical} />
          ),
        }}
      />
      <Tabs.Screen
        name="history"
        options={{
          title: t('tabs.history'),
          tabBarIcon: ({ color, focused }) => (
            <Ionicons name={focused ? 'time' : 'time-outline'} size={24} color={color} />
          ),
        }}
      />
      <Tabs.Screen
        name="settings"
        options={{
          title: t('tabs.settings'),
          tabBarIcon: ({ color, focused }) => (
            <Ionicons name={focused ? 'settings' : 'settings-outline'} size={24} color={color} />
          ),
        }}
      />
    </Tabs>
  );
}
