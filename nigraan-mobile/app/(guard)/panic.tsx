/**
 * Panic (FR-M11-07): a CRITICAL incident, already verified, on every console,
 * and the nearest other guards told over the LAN (FR-M11-07a).
 *
 * **The confirm-or-cancel window is the requirement, not a nicety.** FR-M11-07
 * gives the reason: a phone in a uniform pocket. Five seconds to notice and
 * cancel, on the same button the thumb is already on, because cancelling has
 * to be easier than letting it fire.
 *
 * The press carries a fresh position when the phone has one; otherwise the
 * server uses the last one it holds. One action id per press, so a press that
 * reached the server but lost its answer cannot become two emergencies
 * (FR-M06-06). The press goes through the outbox (FR-M11-08): with the server
 * unreachable it is kept and sent the moment it can be, and the screen says
 * which (FR-M11-09).
 */

import { Ionicons } from '@expo/vector-icons';
import React, { useCallback, useEffect, useRef, useState } from 'react';
import { Pressable, StyleSheet, Text, View } from 'react-native';

import { StateLine } from '../../components/OutboxCard';
import { Screen, Txt } from '../../components/ui';
import { useT } from '../../lib/i18n';
import { currentFix } from '../../lib/location';
import { submit, useOutbox } from '../../lib/outbox';
import { size, usePalette } from '../../lib/theme';

/** FR-M11-07's confirm-or-cancel window, in seconds. */
const CONFIRM_SECONDS = 5;

export default function Panic() {
  const { t } = useT();
  const p = usePalette();
  const outbox = useOutbox();
  const [countdown, setCountdown] = useState<number | null>(null);
  const [pressed, setPressed] = useState<string | null>(null);
  const armed = countdown !== null;
  const entry = outbox.find((e) => e.id === pressed);

  const send = useCallback(async () => {
    const fix = await currentFix();
    setPressed(submit({ kind: 'panic', ...(fix ?? {}) }));
  }, []);

  // Cleared on unmount, so leaving the screen cancels rather than fires.
  const sendRef = useRef(send);
  sendRef.current = send;
  useEffect(() => {
    if (countdown === null) return;
    if (countdown === 0) {
      setCountdown(null);
      void sendRef.current();
      return;
    }
    const timer = setTimeout(() => setCountdown((n) => (n === null ? null : n - 1)), 1000);
    return () => clearTimeout(timer);
  }, [countdown]);

  return (
    <Screen>
      <Txt size={size.title} weight="600" role="header">
        {t('panic.title')}
      </Txt>
      <Txt tone="muted">{t('panic.body')}</Txt>
      <View style={styles.centre}>
        <Pressable
          onPress={() => {
            setPressed(null);
            setCountdown(armed ? null : CONFIRM_SECONDS);
          }}
          accessibilityRole="button"
          accessibilityLabel={
            armed ? `${t('panic.cancel')}. ${t('panic.counting', { n: countdown ?? 0 })}` : t('panic.press')
          }
          style={({ pressed }) => [
            styles.button,
            {
              backgroundColor: armed ? p.raised : p.critical,
              borderColor: p.critical,
              opacity: pressed ? 0.85 : 1,
            },
          ]}
        >
          {armed ? (
            <>
              <Text style={[styles.count, { color: p.critical }]}>{countdown}</Text>
              <Text style={[styles.word, { color: p.ink }]}>{t('panic.cancel')}</Text>
            </>
          ) : (
            <>
              <Ionicons name="alert" size={56} color={p.onCritical} />
              <Text style={[styles.word, { color: p.onCritical }]}>{t('panic.press')}</Text>
            </>
          )}
        </Pressable>
      </View>
      <View accessibilityLiveRegion="assertive">
        {armed ? <Txt weight="600">{t('panic.counting', { n: countdown ?? 0 })}</Txt> : null}
        {entry ? <StateLine entry={entry} /> : null}
        {entry?.state === 'sent' ? <Txt weight="600">{t('panic.sent')}</Txt> : null}
        {entry?.state === 'waiting' || entry?.state === 'refused' ? (
          <Txt tone="critical" weight="600">
            {t('panic.failed')}
          </Txt>
        ) : null}
      </View>
    </Screen>
  );
}

const styles = StyleSheet.create({
  centre: { alignItems: 'center', paddingVertical: 24 },
  button: {
    width: 240,
    height: 240,
    borderRadius: 120,
    borderWidth: 4,
    alignItems: 'center',
    justifyContent: 'center',
    gap: 8,
    padding: 20,
  },
  count: { fontSize: 72, fontWeight: '700' },
  word: { fontSize: 18, fontWeight: '700', textAlign: 'center' },
});
