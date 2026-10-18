/**
 * The guard app's building blocks, on the design tokens (`lib/theme.ts`).
 *
 * Big and plain on purpose: a guard uses this walking, gloved, in sun or at
 * night, so every control is at least 48 points tall, the actions that move an
 * incident are 64, and text never drops below 14.
 */

import React from 'react';
import {
  ActivityIndicator,
  Pressable,
  ScrollView,
  StyleSheet,
  Text,
  View,
  type StyleProp,
  type TextStyle,
  type ViewStyle,
} from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';

import { useT, type Lang } from '../lib/i18n';
import { priorityColour, size, usePalette } from '../lib/theme';

export function Screen({
  children,
  scroll = true,
  testID,
}: {
  children: React.ReactNode;
  scroll?: boolean;
  testID?: string;
}) {
  const p = usePalette();
  const body = scroll ? (
    <ScrollView contentContainerStyle={styles.screenBody} keyboardShouldPersistTaps="handled">
      {children}
    </ScrollView>
  ) : (
    <View style={[styles.screenBody, { flex: 1 }]}>{children}</View>
  );
  return (
    <SafeAreaView style={[styles.screen, { backgroundColor: p.canvas }]} edges={['top']} testID={testID}>
      {body}
    </SafeAreaView>
  );
}

type Tone = 'ink' | 'muted' | 'critical' | 'high';

export function Txt({
  children,
  tone = 'ink',
  size: s = size.body,
  weight = '400',
  style,
  role,
}: {
  children: React.ReactNode;
  tone?: Tone;
  size?: number;
  weight?: '400' | '500' | '600' | '700';
  style?: StyleProp<TextStyle>;
  role?: 'header' | 'alert' | 'text';
}) {
  const p = usePalette();
  const colour = { ink: p.ink, muted: p.inkMuted, critical: p.critical, high: p.high }[tone];
  return (
    <Text
      accessibilityRole={role === 'header' ? 'header' : role === 'alert' ? 'alert' : undefined}
      style={[{ color: colour, fontSize: s, fontWeight: weight, lineHeight: Math.round(s * 1.45) }, style]}
    >
      {children}
    </Text>
  );
}

export function Heading({ children }: { children: React.ReactNode }) {
  return (
    <Txt size={size.title} weight="600" role="header">
      {children}
    </Txt>
  );
}

/** A small upper section label. */
export function Label({ children }: { children: React.ReactNode }) {
  return (
    <Txt size={size.caption} weight="600" tone="muted" style={styles.label}>
      {children}
    </Txt>
  );
}

type Variant = 'primary' | 'secondary' | 'critical' | 'quiet';

export function Button({
  label,
  onPress,
  variant = 'secondary',
  big = false,
  busy = false,
  disabled = false,
  testID,
  accessibilityLabel,
}: {
  label: string;
  onPress: () => void;
  variant?: Variant;
  big?: boolean;
  busy?: boolean;
  disabled?: boolean;
  testID?: string;
  accessibilityLabel?: string;
}) {
  const p = usePalette();
  const look: Record<Variant, { bg: string; fg: string; border: string }> = {
    primary: { bg: p.ink, fg: p.canvas, border: p.ink },
    secondary: { bg: p.raised, fg: p.ink, border: p.lineStrong },
    critical: { bg: p.critical, fg: p.onCritical, border: p.critical },
    quiet: { bg: 'transparent', fg: p.ink, border: 'transparent' },
  };
  const v = look[variant];
  const off = disabled || busy;
  return (
    <Pressable
      onPress={onPress}
      disabled={off}
      testID={testID}
      accessibilityRole="button"
      accessibilityLabel={accessibilityLabel ?? label}
      accessibilityState={{ disabled: off, busy }}
      style={({ pressed }) => [
        styles.button,
        {
          minHeight: big ? size.action : size.touch,
          backgroundColor: v.bg,
          borderColor: v.border,
          opacity: off ? 0.55 : pressed ? 0.8 : 1,
        },
      ]}
    >
      {busy ? <ActivityIndicator color={v.fg} /> : null}
      <Text style={{ color: v.fg, fontSize: big ? 18 : size.body, fontWeight: '600', textAlign: 'center' }}>
        {label}
      </Text>
    </Pressable>
  );
}

export function Card({ children, style }: { children: React.ReactNode; style?: StyleProp<ViewStyle> }) {
  const p = usePalette();
  return (
    <View style={[styles.card, { backgroundColor: p.panel, borderColor: p.line }, style]}>{children}</View>
  );
}

/** Priority in word and colour; never the colour alone. */
export function PriorityTag({ priority }: { priority: string }) {
  const p = usePalette();
  const { tx } = useT();
  const colour = priorityColour(p, priority);
  const critical = priority === 'CRITICAL';
  return (
    <View style={[styles.tag, { borderColor: colour, backgroundColor: critical ? colour : 'transparent' }]}>
      <Text style={{ color: critical ? p.onCritical : colour, fontSize: size.label, fontWeight: '700' }}>
        {tx(`priority.${priority}`, priority)}
      </Text>
    </View>
  );
}

/** A dot and a word, for a state. */
export function StateDot({ colour, label }: { colour: string; label: string }) {
  return (
    <View style={styles.row}>
      <View style={[styles.dot, { backgroundColor: colour }]} />
      <Txt size={size.label}>{label}</Txt>
    </View>
  );
}

/** English | اردو, as two buttons, each named in its own language. */
export function LanguageSwitch() {
  const p = usePalette();
  const { lang, setLang, t } = useT();
  const option = (value: Lang, label: string) => {
    const on = lang === value;
    return (
      <Pressable
        key={value}
        onPress={() => setLang(value)}
        accessibilityRole="radio"
        accessibilityState={{ checked: on }}
        accessibilityLabel={label}
        style={[
          styles.langOption,
          { backgroundColor: on ? p.ink : 'transparent', borderColor: p.lineStrong },
        ]}
      >
        <Text style={{ color: on ? p.canvas : p.ink, fontSize: size.body, fontWeight: '600' }}>{label}</Text>
      </Pressable>
    );
  };
  return (
    <View accessibilityRole="radiogroup" style={[styles.row, { gap: 8 }]}>
      {option('en', t('language.en'))}
      {option('ur', t('language.ur'))}
    </View>
  );
}

/** A choice from a short bounded list (a decline reason, an outcome). */
export function Choice({
  options,
  value,
  onChange,
  label,
}: {
  options: { value: string; label: string }[];
  value: string | null;
  onChange: (v: string) => void;
  label: string;
}) {
  const p = usePalette();
  return (
    <View accessibilityRole="radiogroup" accessibilityLabel={label} style={{ gap: 8 }}>
      {options.map((o) => {
        const on = value === o.value;
        return (
          <Pressable
            key={o.value}
            onPress={() => onChange(o.value)}
            accessibilityRole="radio"
            accessibilityState={{ checked: on }}
            accessibilityLabel={o.label}
            style={[
              styles.choice,
              { borderColor: on ? p.ink : p.lineStrong, backgroundColor: on ? p.raised : 'transparent' },
            ]}
          >
            <View style={[styles.radio, { borderColor: p.ink }]}>
              {on ? <View style={[styles.radioInner, { backgroundColor: p.ink }]} /> : null}
            </View>
            <Text style={{ color: p.ink, fontSize: size.body, flexShrink: 1 }}>{o.label}</Text>
          </Pressable>
        );
      })}
    </View>
  );
}

export const styles = StyleSheet.create({
  screen: { flex: 1 },
  screenBody: { padding: size.gutter, gap: 16, paddingBottom: 32 },
  label: { letterSpacing: 0.6, textTransform: 'uppercase' },
  button: {
    borderWidth: 1,
    borderRadius: size.radius,
    paddingHorizontal: 16,
    alignItems: 'center',
    justifyContent: 'center',
    flexDirection: 'row',
    gap: 8,
  },
  card: { borderWidth: 1, borderRadius: size.radius, padding: 16, gap: 10 },
  tag: { borderWidth: 1, borderRadius: 4, paddingHorizontal: 8, paddingVertical: 2, alignSelf: 'flex-start' },
  row: { flexDirection: 'row', alignItems: 'center', gap: 8 },
  dot: { width: 10, height: 10, borderRadius: 5 },
  langOption: {
    flex: 1,
    minHeight: size.touch,
    borderWidth: 1,
    borderRadius: size.radius,
    alignItems: 'center',
    justifyContent: 'center',
  },
  choice: {
    minHeight: size.touch,
    borderWidth: 1,
    borderRadius: size.radius,
    paddingHorizontal: 14,
    paddingVertical: 10,
    flexDirection: 'row',
    alignItems: 'center',
    gap: 12,
  },
  radio: {
    width: 20,
    height: 20,
    borderRadius: 10,
    borderWidth: 2,
    alignItems: 'center',
    justifyContent: 'center',
  },
  radioInner: { width: 10, height: 10, borderRadius: 5 },
});
