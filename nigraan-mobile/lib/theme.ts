/**
 * The guard app's colours (F3, scene 5): the web console's design tokens
 * (`nigraan-frontend/src/design-system/tokens.css`), the same measured values,
 * so a CRITICAL is the same red on the phone as on the console and every pair
 * here clears the contrast the web build checks.
 *
 * **Light in daylight, dark at night, by the phone's own setting.** A guard
 * reads this outdoors at noon, where a dark screen is a mirror, and at 3 a.m.,
 * where a white one is a torch. Colour means something or it is not there:
 * graphite chrome, hue only for priority and state, red for CRITICAL alone.
 */

import { useColorScheme } from 'react-native';

export interface Palette {
  canvas: string;
  panel: string;
  raised: string;
  line: string;
  lineStrong: string;
  ink: string;
  inkMuted: string;
  focus: string;
  critical: string;
  onCritical: string;
  high: string;
  medium: string;
  low: string;
  healthy: string;
  video: string;
  onVideo: string;
}

const dark: Palette = {
  canvas: '#0E0F0E',
  panel: '#151715',
  raised: '#1C1F1C',
  line: '#2A2E2A',
  lineStrong: '#676C67',
  ink: '#E6E3DA',
  inkMuted: '#8A8F88',
  focus: '#8DB8C8',
  critical: '#E7555A',
  onCritical: '#0E0F0E',
  high: '#EF8A2B',
  medium: '#CFAE3E',
  low: '#8A8F88',
  healthy: '#4A9E73',
  video: '#0A0B0A',
  onVideo: '#E6E3DA',
};

const light: Palette = {
  canvas: '#F4F2EC',
  panel: '#ECE9E1',
  raised: '#FFFFFF',
  line: '#D6D2C8',
  lineStrong: '#7F847F',
  ink: '#141513',
  inkMuted: '#646862',
  focus: '#3E6E81',
  critical: '#CB1D22',
  onCritical: '#FFFFFF',
  high: '#914C0B',
  medium: '#6F5D1C',
  low: '#646862',
  healthy: '#367353',
  video: '#0A0B0A',
  onVideo: '#E6E3DA',
};

export function usePalette(): Palette {
  return useColorScheme() === 'light' ? light : dark;
}

export function priorityColour(p: Palette, priority: string): string {
  switch (priority) {
    case 'CRITICAL':
      return p.critical;
    case 'HIGH':
      return p.high;
    case 'MEDIUM':
      return p.medium;
    default:
      return p.low;
  }
}

/** Spacing and type, in one place. Touch targets are at least 48 points. */
export const size = {
  touch: 48,
  action: 64,
  radius: 6,
  gutter: 16,
  body: 16,
  label: 14,
  caption: 12,
  title: 22,
  display: 28,
};
