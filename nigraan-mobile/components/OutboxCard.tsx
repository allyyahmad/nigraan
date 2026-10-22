/**
 * What the guard did that the server does not have yet (FR-M11-09): each
 * action with its state, so a guard never assumes an update arrived.
 */

import React from 'react';
import { View } from 'react-native';

import { useT, type Key } from '../lib/i18n';
import { dismiss, useOutbox, type ActionState, type Entry } from '../lib/outbox';
import { size, usePalette } from '../lib/theme';
import { Button, Card, Label, StateDot, Txt } from './ui';

const STATE_KEY: Record<ActionState, Key> = {
  waiting: 'queue.waiting',
  sending: 'queue.sending',
  sent: 'queue.sent',
  refused: 'queue.refused',
};

/** "Accept", "I am on scene", "Go off duty", "Panic": what the guard pressed. */
export function actionLabel(entry: Entry, t: (key: Key) => string): string {
  if (entry.kind === 'duty') return t(entry.status === 'OFF_DUTY' ? 'duty.goOff' : 'duty.goOn');
  if (entry.kind === 'panic') return t('panic.title');
  switch (entry.to) {
    case 'ACKNOWLEDGED':
      return t('action.accept');
    case 'ON_SCENE':
      return t('action.onScene');
    case 'RESOLVED':
      return t('action.resolve');
    default:
      return t('action.decline');
  }
}

export function StateLine({ entry }: { entry: Entry }) {
  const { t } = useT();
  const p = usePalette();
  const colour = entry.state === 'sent' ? p.healthy : entry.state === 'refused' ? p.critical : p.medium;
  return (
    <View style={{ gap: 4 }} accessibilityLiveRegion="polite" testID={`action-${entry.state}`}>
      <StateDot colour={colour} label={`${actionLabel(entry, t)}: ${t(STATE_KEY[entry.state])}`} />
      {entry.state === 'refused' && entry.refusal ? (
        <Txt size={size.label} tone="muted">
          {entry.refusal}
        </Txt>
      ) : null}
    </View>
  );
}

export function OutboxCard() {
  const { t } = useT();
  const unsent = useOutbox().filter((e) => e.state !== 'sent');
  if (unsent.length === 0) return null;
  return (
    <Card>
      <Label>{t('queue.title')}</Label>
      {unsent.map((e) => (
        <View key={e.id} style={{ flexDirection: 'row', alignItems: 'center', gap: 8 }}>
          <View style={{ flex: 1 }}>
            <StateLine entry={e} />
          </View>
          {e.state === 'refused' ? (
            <Button label={t('queue.ok')} variant="quiet" onPress={() => dismiss(e.id)} />
          ) : null}
        </View>
      ))}
      {unsent.some((e) => e.state === 'waiting') ? (
        <Txt size={size.label} tone="muted">
          {t('queue.note')}
        </Txt>
      ) : null}
    </Card>
  );
}
