/**
 * The guard app's building blocks, on the design tokens (`lib/theme.ts`).
 *
 * Big and plain on purpose: a guard uses this walking, gloved, in sun or at
 * night, so every control is at least 48 points tall, the actions that move an
 * incident are 60, and text never drops below 12. Steel blue is the next thing
 * to do; priority colours say how urgent; red is CRITICAL and panic alone.
 */

import { Ionicons } from '@expo/vector-icons';
import React from 'react';
import {
  ActivityIndicator,
  Modal,
  Pressable,
  ScrollView,
  StyleSheet,
  Text,
  View,
  type StyleProp,
  type TextStyle,
  type ViewStyle,
} from 'react-native';
import { SafeAreaView, useSafeAreaInsets } from 'react-native-safe-area-context';

import { useT, type Lang } from '../lib/i18n';
import { priorityColour, size, tint, usePalette } from '../lib/theme';

export type IconName = keyof typeof Ionicons.glyphMap;

export function Screen({
  children,
  scroll = true,
  testID,
  header,
  footer,
}: {
  children: React.ReactNode;
  scroll?: boolean;
  testID?: string;
  /** Above the scrolling part, never scrolled away. */
  header?: React.ReactNode;
  /** Below it, pinned: the screen's next action stays in reach. */
  footer?: React.ReactNode;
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
      {header}
      <View style={{ flex: 1 }}>{body}</View>
      {footer ? (
        <View style={[styles.footer, { backgroundColor: p.panel, borderTopColor: p.line }]}>{footer}</View>
      ) : null}
    </SafeAreaView>
  );
}

/** A screen's title, with a back arrow when it was opened from another. */
export function ScreenHeader({
  title,
  onBack,
  right,
}: {
  title: string;
  onBack?: () => void;
  right?: React.ReactNode;
}) {
  const p = usePalette();
  const { t, rtl } = useT();
  return (
    <View style={[styles.header, onBack ? { borderBottomWidth: 1, borderBottomColor: p.line } : null]}>
      {onBack ? (
        <Pressable
          onPress={onBack}
          accessibilityRole="button"
          accessibilityLabel={t('common.back')}
          hitSlop={8}
          style={({ pressed }) => [styles.back, { backgroundColor: pressed ? p.raised : 'transparent' }]}
        >
          <Ionicons name={rtl ? 'chevron-forward' : 'chevron-back'} size={26} color={p.ink} />
        </Pressable>
      ) : null}
      <Txt size={onBack ? 20 : size.title} weight="700" role="header" style={{ flex: 1 }}>
        {title}
      </Txt>
      {right}
    </View>
  );
}

type Tone = 'ink' | 'muted' | 'critical' | 'high' | 'action';

export function Txt({
  children,
  tone = 'ink',
  size: s = size.body,
  weight = '400',
  style,
  role,
  numberOfLines,
}: {
  children: React.ReactNode;
  tone?: Tone;
  size?: number;
  weight?: '400' | '500' | '600' | '700';
  style?: StyleProp<TextStyle>;
  role?: 'header' | 'alert' | 'text';
  numberOfLines?: number;
}) {
  const p = usePalette();
  const { rtl } = useT();
  const colour = { ink: p.ink, muted: p.inkMuted, critical: p.critical, high: p.high, action: p.action }[
    tone
  ];
  return (
    <Text
      numberOfLines={numberOfLines}
      accessibilityRole={role === 'header' ? 'header' : role === 'alert' ? 'alert' : undefined}
      // Aligned with the screen, not its own script: a camera's English name on
      // an Urdu screen sat on the left while the Urdu label above it sat right.
      style={[
        {
          color: colour,
          fontSize: s,
          fontWeight: weight,
          lineHeight: Math.round(s * 1.4),
          textAlign: rtl ? 'right' : 'left',
        },
        style,
      ]}
    >
      {children}
    </Text>
  );
}

export function Heading({ children }: { children: React.ReactNode }) {
  return (
    <Txt size={size.title} weight="700" role="header">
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
  icon,
  testID,
  accessibilityLabel,
}: {
  label: string;
  onPress: () => void;
  variant?: Variant;
  big?: boolean;
  busy?: boolean;
  disabled?: boolean;
  icon?: IconName;
  testID?: string;
  accessibilityLabel?: string;
}) {
  const p = usePalette();
  const look: Record<Variant, { bg: string; fg: string; border: string }> = {
    primary: { bg: p.action, fg: p.onAction, border: p.action },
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
          opacity: off ? 0.5 : pressed ? 0.82 : 1,
          transform: [{ scale: pressed && !off ? 0.985 : 1 }],
        },
      ]}
    >
      {busy ? (
        <ActivityIndicator color={v.fg} />
      ) : icon ? (
        <Ionicons name={icon} size={big ? 22 : 18} color={v.fg} />
      ) : null}
      <Text style={{ color: v.fg, fontSize: big ? 18 : size.body, fontWeight: '700', textAlign: 'center' }}>
        {label}
      </Text>
    </Pressable>
  );
}

export function Card({
  children,
  style,
  accent,
}: {
  children: React.ReactNode;
  style?: StyleProp<ViewStyle>;
  /** A coloured edge along the start side: a priority, or the duty state. */
  accent?: string;
}) {
  const p = usePalette();
  return (
    <View
      style={[
        styles.card,
        { backgroundColor: p.panel, borderColor: p.line },
        accent ? { borderStartWidth: 4, borderStartColor: accent } : null,
        style,
      ]}
    >
      {children}
    </View>
  );
}

/** Priority in word and colour; never the colour alone. */
export function PriorityTag({ priority }: { priority: string }) {
  const p = usePalette();
  const { tx } = useT();
  const colour = priorityColour(p, priority);
  const critical = priority === 'CRITICAL';
  return (
    <View
      style={[
        styles.tag,
        { borderColor: tint(colour, 0.55), backgroundColor: critical ? colour : tint(colour, 0.14) },
      ]}
    >
      <Text
        style={{ color: critical ? p.onCritical : colour, fontSize: size.caption + 1, fontWeight: '700' }}
      >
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

/** The connection, as the console's status pill: a dot and a word in a capsule. */
export function Pill({ colour, label }: { colour: string; label: string }) {
  const p = usePalette();
  return (
    <View style={[styles.pill, { backgroundColor: tint(colour, 0.12), borderColor: tint(colour, 0.4) }]}>
      <View style={[styles.dot, { width: 8, height: 8, backgroundColor: colour }]} />
      <Text style={{ color: p.ink, fontSize: size.label, fontWeight: '600' }}>{label}</Text>
    </View>
  );
}

/** A person's initials in a tinted circle. */
export function Avatar({ name, big = false }: { name: string; big?: boolean }) {
  const p = usePalette();
  const initials = name
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((w) => w[0]?.toUpperCase())
    .join('');
  const d = big ? 52 : 44;
  return (
    <View
      accessibilityElementsHidden
      importantForAccessibility="no"
      style={{
        width: d,
        height: d,
        borderRadius: d / 2,
        backgroundColor: tint(p.action, 0.18),
        alignItems: 'center',
        justifyContent: 'center',
      }}
    >
      {/* Ink, not steel blue: blue on the pale blue circle was 4:1 in daylight. */}
      <Text style={{ color: p.ink, fontSize: big ? 18 : 16, fontWeight: '700' }}>{initials}</Text>
    </View>
  );
}

/** An icon in a soft tinted square, to start a row or a card. */
export function IconTile({ name, colour }: { name: IconName; colour?: string }) {
  const p = usePalette();
  const c = colour ?? p.action;
  return (
    <View style={[styles.iconTile, { backgroundColor: tint(c, 0.14) }]}>
      <Ionicons name={name} size={20} color={c} />
    </View>
  );
}

/**
 * A segmented switch: one choice from two or three, the chosen one raised and
 * edged in steel blue. `role` keeps what each is to a screen reader: tabs for
 * a filter, radios for a setting.
 */
export function Segmented<T extends string>({
  options,
  value,
  onChange,
  role = 'tab',
  label,
}: {
  options: { value: T; label: string }[];
  value: T;
  onChange: (v: T) => void;
  role?: 'tab' | 'radio';
  label?: string;
}) {
  const p = usePalette();
  return (
    <View
      accessibilityRole={role === 'tab' ? 'tablist' : 'radiogroup'}
      accessibilityLabel={label}
      style={[styles.segmented, { backgroundColor: p.panel, borderColor: p.line }]}
    >
      {options.map((o) => {
        const on = value === o.value;
        return (
          <Pressable
            key={o.value}
            onPress={() => onChange(o.value)}
            accessibilityRole={role}
            accessibilityState={role === 'tab' ? { selected: on } : { checked: on }}
            // Also as ARIA: the browser build left a radio without aria-checked.
            aria-checked={role === 'radio' ? on : undefined}
            aria-selected={role === 'tab' ? on : undefined}
            accessibilityLabel={o.label}
            style={[
              styles.segment,
              on
                ? { backgroundColor: p.raised, borderColor: p.action }
                : { backgroundColor: 'transparent', borderColor: 'transparent' },
            ]}
          >
            <Text
              style={{
                color: on ? p.ink : p.inkMuted,
                fontSize: size.label + 1,
                fontWeight: on ? '700' : '600',
              }}
            >
              {o.label}
            </Text>
          </Pressable>
        );
      })}
    </View>
  );
}

/** English | اردو, each named in its own language. */
export function LanguageSwitch() {
  const { lang, setLang, t } = useT();
  return (
    <Segmented<Lang>
      role="radio"
      label={t('settings.language')}
      value={lang}
      onChange={setLang}
      options={[
        { value: 'en', label: t('language.en') },
        { value: 'ur', label: t('language.ur') },
      ]}
    />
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
            aria-checked={on}
            accessibilityLabel={o.label}
            style={[
              styles.choice,
              {
                borderColor: on ? p.action : p.line,
                backgroundColor: on ? tint(p.action, 0.12) : p.raised,
                borderWidth: on ? 2 : 1,
              },
            ]}
          >
            <View style={[styles.radio, { borderColor: on ? p.action : p.lineStrong }]}>
              {on ? <View style={[styles.radioInner, { backgroundColor: p.action }]} /> : null}
            </View>
            <Text
              style={{ color: p.ink, fontSize: size.body, fontWeight: on ? '600' : '400', flexShrink: 1 }}
            >
              {o.label}
            </Text>
          </Pressable>
        );
      })}
    </View>
  );
}

/** A group of rows on one card, as a phone's own settings are laid out. */
export function Group({ title, children }: { title?: string; children: React.ReactNode }) {
  const p = usePalette();
  const rows = React.Children.toArray(children).filter(Boolean);
  return (
    <View style={{ gap: 8 }}>
      {title ? <Label>{title}</Label> : null}
      <View style={[styles.group, { backgroundColor: p.panel, borderColor: p.line }]}>
        {rows.map((row, i) => (
          <View key={i} style={i > 0 ? { borderTopWidth: 1, borderTopColor: p.line } : null}>
            {row}
          </View>
        ))}
      </View>
    </View>
  );
}

/** One row of a group: an icon, a title, what it says now, and a control. */
export function Row({
  icon,
  title,
  detail,
  right,
  children,
}: {
  icon: IconName;
  title: string;
  detail?: string;
  right?: React.ReactNode;
  children?: React.ReactNode;
}) {
  return (
    <View style={{ padding: 14, gap: 12 }}>
      <View style={[styles.row, { gap: 12 }]}>
        <IconTile name={icon} />
        <View style={{ flex: 1, gap: 2 }}>
          <Txt weight="600">{title}</Txt>
          {detail ? (
            <Txt size={size.label} tone="muted">
              {detail}
            </Txt>
          ) : null}
        </View>
        {right}
      </View>
      {children}
    </View>
  );
}

/**
 * How far the response has got: each step a dot on a line, the steps behind
 * ticked, the one now filled in steel blue. Read as a list.
 */
export function Stepper({ steps, current }: { steps: string[]; current: number }) {
  const p = usePalette();
  return (
    <View role="list" style={styles.stepper}>
      {steps.map((label, i) => {
        const done = i < current;
        const now = i === current;
        return (
          <View
            key={label}
            role="listitem"
            accessibilityLabel={label}
            accessibilityState={{ selected: now }}
            style={{ flex: 1, alignItems: 'center', gap: 6 }}
          >
            <View style={[styles.row, { width: '100%', gap: 0 }]}>
              <View
                style={[
                  styles.stepLine,
                  { backgroundColor: i === 0 ? 'transparent' : done || now ? p.action : p.line },
                ]}
              />
              <View
                style={[
                  styles.stepDot,
                  now
                    ? { backgroundColor: p.action, borderColor: tint(p.action, 0.35), borderWidth: 4 }
                    : done
                      ? { backgroundColor: tint(p.action, 0.22), borderColor: 'transparent' }
                      : { backgroundColor: p.raised, borderColor: p.lineStrong },
                ]}
              >
                {done ? <Ionicons name="checkmark" size={14} color={p.action} /> : null}
              </View>
              <View
                style={[
                  styles.stepLine,
                  { backgroundColor: i === steps.length - 1 ? 'transparent' : done ? p.action : p.line },
                ]}
              />
            </View>
            <Text
              numberOfLines={2}
              style={{
                color: now ? p.ink : done ? p.ink : p.inkMuted,
                fontSize: size.caption,
                fontWeight: now ? '700' : '500',
                textAlign: 'center',
              }}
            >
              {label}
            </Text>
          </View>
        );
      })}
    </View>
  );
}

/**
 * A sheet from the bottom of the screen, over what is there: a choice and its
 * confirmation together, in reach of the thumb, never under the tab bar.
 */
export function BottomSheet({
  open,
  title,
  onClose,
  children,
}: {
  open: boolean;
  title: string;
  onClose: () => void;
  children: React.ReactNode;
}) {
  const p = usePalette();
  const insets = useSafeAreaInsets();
  return (
    <Modal visible={open} transparent animationType="slide" onRequestClose={onClose}>
      <View style={styles.sheetFrame}>
        <Pressable
          style={[StyleSheet.absoluteFill, { backgroundColor: tint(p.video, 0.6) }]}
          onPress={onClose}
          accessibilityLabel={title}
          accessibilityRole="none"
        />
        <View
          accessibilityViewIsModal
          style={[
            styles.sheet,
            { backgroundColor: p.panel, borderColor: p.line, paddingBottom: 20 + insets.bottom },
          ]}
        >
          <View style={[styles.grabber, { backgroundColor: p.lineStrong }]} />
          <Txt size={20} weight="700" role="header">
            {title}
          </Txt>
          {children}
        </View>
      </View>
    </Modal>
  );
}

export const styles = StyleSheet.create({
  screen: { flex: 1 },
  screenBody: { padding: size.gutter, gap: 16, paddingBottom: 32 },
  header: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 6,
    paddingHorizontal: size.gutter,
    paddingTop: 10,
    paddingBottom: 10,
    minHeight: 56,
  },
  back: {
    width: 44,
    height: 44,
    borderRadius: 22,
    alignItems: 'center',
    justifyContent: 'center',
    marginStart: -8,
  },
  footer: { borderTopWidth: 1, padding: size.gutter, gap: 10 },
  label: { letterSpacing: 0.8, textTransform: 'uppercase' },
  button: {
    borderWidth: 1,
    borderRadius: size.radius,
    paddingHorizontal: 18,
    alignItems: 'center',
    justifyContent: 'center',
    flexDirection: 'row',
    gap: 10,
  },
  card: { borderWidth: 1, borderRadius: size.card, padding: 16, gap: 10 },
  tag: {
    borderWidth: 1,
    borderRadius: 999,
    paddingHorizontal: 10,
    paddingVertical: 3,
    alignSelf: 'flex-start',
  },
  row: { flexDirection: 'row', alignItems: 'center', gap: 8 },
  dot: { width: 10, height: 10, borderRadius: 5 },
  pill: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 8,
    borderWidth: 1,
    borderRadius: 999,
    paddingHorizontal: 12,
    paddingVertical: 6,
  },
  iconTile: { width: 36, height: 36, borderRadius: 10, alignItems: 'center', justifyContent: 'center' },
  segmented: { flexDirection: 'row', borderWidth: 1, borderRadius: size.radius + 2, padding: 4, gap: 4 },
  segment: {
    flex: 1,
    minHeight: size.touch - 4,
    borderWidth: 1.5,
    borderRadius: size.radius,
    alignItems: 'center',
    justifyContent: 'center',
  },
  choice: {
    minHeight: size.touch + 4,
    borderRadius: size.radius,
    paddingHorizontal: 14,
    paddingVertical: 10,
    flexDirection: 'row',
    alignItems: 'center',
    gap: 12,
  },
  radio: {
    width: 22,
    height: 22,
    borderRadius: 11,
    borderWidth: 2,
    alignItems: 'center',
    justifyContent: 'center',
  },
  radioInner: { width: 10, height: 10, borderRadius: 5 },
  group: { borderWidth: 1, borderRadius: size.card, overflow: 'hidden' },
  stepper: { flexDirection: 'row', alignItems: 'flex-start' },
  stepLine: { flex: 1, height: 2 },
  stepDot: {
    width: 24,
    height: 24,
    borderRadius: 12,
    borderWidth: 1.5,
    alignItems: 'center',
    justifyContent: 'center',
  },
  sheetFrame: { flex: 1, justifyContent: 'flex-end' },
  sheet: {
    borderTopLeftRadius: 20,
    borderTopRightRadius: 20,
    borderWidth: 1,
    borderBottomWidth: 0,
    paddingHorizontal: size.gutter + 4,
    paddingTop: 10,
    gap: 14,
    maxWidth: 640,
    width: '100%',
    alignSelf: 'center',
  },
  grabber: { width: 40, height: 4, borderRadius: 2, alignSelf: 'center', marginBottom: 4, opacity: 0.6 },
});
