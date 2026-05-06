/**
 * Guard group layout — authenticated guard screens with bottom tab navigation.
 *
 * Tabs: Home | Panic | History | Settings
 * The Panic tab uses a large red circle to match the full-screen-red design spec.
 */

import React from 'react';
import { Tabs } from 'expo-router';
import { View, StyleSheet, Platform } from 'react-native';
import { Ionicons } from '@expo/vector-icons';

function TabBarIcon({
  name,
  focused,
}: {
  name: keyof typeof Ionicons.glyphMap;
  focused: boolean;
}) {
  return (
    <Ionicons
      name={name}
      size={24}
      color={focused ? '#F9FAFB' : '#4B5563'}
    />
  );
}

function PanicTabIcon({ focused }: { focused: boolean }) {
  return (
    <View style={[styles.panicDot, focused && styles.panicDotFocused]}>
      <Ionicons
        name="alert"
        size={19}
        color={focused ? '#FFFFFF' : '#DC2626'}
      />
    </View>
  );
}

export default function GuardLayout() {
  return (
    <Tabs
      screenOptions={{
        headerShown: false,
        tabBarStyle: styles.tabBar,
        tabBarActiveTintColor: '#F9FAFB',
        tabBarInactiveTintColor: '#4B5563',
        tabBarLabelStyle: styles.tabLabel,
      }}
    >
      <Tabs.Screen
        name="index"
        options={{
          title: 'Home',
          tabBarIcon: ({ focused }) => (
            <TabBarIcon name="home" focused={focused} />
          ),
        }}
      />
      <Tabs.Screen
        name="panic"
        options={{
          title: 'PANIC',
          tabBarIcon: ({ focused }) => <PanicTabIcon focused={focused} />,
          tabBarActiveTintColor: '#DC2626',
          tabBarInactiveTintColor: '#DC2626',
          tabBarLabelStyle: [styles.tabLabel, styles.panicLabel],
        }}
      />
      <Tabs.Screen
        name="history"
        options={{
          title: 'History',
          tabBarIcon: ({ focused }) => (
            <TabBarIcon name="list" focused={focused} />
          ),
        }}
      />
      <Tabs.Screen
        name="settings"
        options={{
          title: 'Settings',
          tabBarIcon: ({ focused }) => (
            <TabBarIcon name="settings" focused={focused} />
          ),
        }}
      />
      {/* Incident detail is a modal stack pushed from HomeScreen — hide from tabs */}
      <Tabs.Screen
        name="incident/[id]"
        options={{
          href: null, // not shown in tab bar
        }}
      />
    </Tabs>
  );
}

const styles = StyleSheet.create({
  tabBar: {
    backgroundColor: '#0F1117',
    borderTopColor: '#1F2937',
    borderTopWidth: 1,
    height: Platform.OS === 'ios' ? 84 : 64,
    paddingBottom: Platform.OS === 'ios' ? 20 : 8,
    paddingTop: 8,
  },
  tabLabel: {
    fontSize: 11,
    fontWeight: '600',
  },
  panicLabel: {
    color: '#DC2626',
    fontWeight: '800',
    letterSpacing: 0.8,
  },
  panicDot: {
    width: 36,
    height: 36,
    borderRadius: 18,
    backgroundColor: '#1F0000',
    alignItems: 'center',
    justifyContent: 'center',
    borderWidth: 2,
    borderColor: '#7F1D1D',
  },
  panicDotFocused: {
    backgroundColor: '#DC2626',
    borderColor: '#EF4444',
  },
});
