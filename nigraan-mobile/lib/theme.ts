/**
 * The guard app's colours (F3, scene 5): the web console's design tokens
 * (`nigraan-frontend/src/design-system/tokens.css`), the same measured values,
 * so a CRITICAL is the same red on the phone as on the console and every pair
 * here clears the contrast the web build checks.
 *
 * **Light in daylight, dark at night, by the phone's own setting.** A guard
 * reads this outdoors at noon, where a dark screen is a mirror, and at 3 a.m.,
 * where a white one is a torch. Colour means something or it is not there:
 * cool graphite chrome, steel blue for what the guard can do next, hue for
 * priority and state, red for CRITICAL and the panic button alone.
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
  /** The next thing to do: main buttons, what is chosen, the active tab. */
  action: string;
  onAction: string;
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

// Palette B (2026-12-08), as on the console.
const dark: Palette = {
  canvas: '#15181A',
  panel: '#1B1F22',
  raised: '#23282C',
  line: '#30373C',
  lineStrong: '#6C757C',
  ink: '#E2E5E7',
  inkMuted: '#A1A9AF',
  action: '#7FB0DA',
  onAction: '#0F1214',
  focus: '#7FB0DA',
  critical: '#F06A6E',
  onCritical: '#0F1214',
  high: '#EF8A2B',
  medium: '#CFAE3E',
  low: '#A1A9AF',
  healthy: '#55AA7E',
  video: '#0A0B0A',
  onVideo: '#E6E3DA',
};

const light: Palette = {
  canvas: '#EDF0F3',
  panel: '#F6F8F9',
  raised: '#FFFFFF',
  line: '#D8DEE3',
  lineStrong: '#78818A',
  ink: '#1C2226',
  inkMuted: '#545D65',
  action: '#2D6BA3',
  onAction: '#FFFFFF',
  focus: '#2D6BA3',
  critical: '#CB1D22',
  onCritical: '#FFFFFF',
  high: '#914C0B',
  medium: '#6F5D1C',
  low: '#545D65',
  healthy: '#367353',
  video: '#0A0B0A',
  onVideo: '#E6E3DA',
};

export function usePalette(): Palette {
  return useColorScheme() === 'light' ? light : dark;
}

/** A colour at some opacity, for tinted fills: `tint(p.action, 0.15)`. */
export function tint(hex: string, alpha: number): string {
  const n = parseInt(hex.slice(1), 16);
  return `rgba(${(n >> 16) & 255}, ${(n >> 8) & 255}, ${n & 255}, ${alpha})`;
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
  action: 60,
  /** Buttons and fields. */
  radius: 10,
  /** Cards and sheets. */
  card: 14,
  gutter: 16,
  body: 16,
  label: 14,
  caption: 12,
  title: 24,
  display: 28,
};
