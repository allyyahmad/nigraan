/**
 * One assignment (FR-M11-04 to -06; F3, scene 5): what, where, since when, a
 * map of the place, and the next step, one large button at a time.
 *
 * - **Assigned**: Accept, or Cannot go with a bounded reason, which returns it
 *   to the control room for someone else (FR-M06-17).
 * - **On the way**: I am on scene.
 * - **On scene**: Resolve, saying what was found (FR-M11-06), the only ground
 *   truth the system ever receives from the field.
 *
 * Which steps are offered comes from the server (`allowed_transitions`), so
 * the app keeps no copy of the state machine to drift. A step that does not
 * go through says so and stays, to be tried again; F4 adds the offline queue
 * that keeps it and sends it when the link returns (FR-M11-08, -09).
 */

import { useLocalSearchParams, useRouter } from 'expo-router';
import React, { useMemo, useState } from 'react';
import { StyleSheet, View } from 'react-native';

import { IncidentMap } from '../../../components/IncidentMap';
import { StateLine } from '../../../components/OutboxCard';
import { Button, Card, Choice, Label, PriorityTag, Screen, Txt } from '../../../components/ui';
import { useAssignmentsQuery } from '../../../lib/api';
import { ago, useT, whatOf } from '../../../lib/i18n';
import { shownStatus, submit, useOutbox } from '../../../lib/outbox';
import { size, usePalette } from '../../../lib/theme';
import type { GuardOutcome, IncidentStatus, RejectionReason } from '../../../types';

const REASONS: RejectionReason[] = ['ALREADY_ENGAGED', 'TOO_FAR', 'NEEDS_BACKUP', 'OFF_DUTY', 'OTHER'];
const OUTCOMES: GuardOutcome[] = ['REAL_INCIDENT', 'NOTHING_FOUND', 'ALREADY_RESOLVED'];

type Sheet = null | 'decline' | 'resolve';

/** What a guard may do next after a step still on its way: the guard's half of the state machine. */
const NEXT: Partial<Record<IncidentStatus, IncidentStatus[]>> = {
  ACKNOWLEDGED: ['ON_SCENE'],
  ON_SCENE: ['RESOLVED'],
};

export default function Assignment() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const router = useRouter();
  const { t, tx } = useT();
  const p = usePalette();
  const all = useAssignmentsQuery({ activeOnly: false });
  const outbox = useOutbox();
  const [sheet, setSheet] = useState<Sheet>(null);
  const [reason, setReason] = useState<RejectionReason | null>(null);
  const [outcome, setOutcome] = useState<GuardOutcome | null>(null);

  const a = useMemo(() => all.data?.find((x) => x.incident_id === id), [all.data, id]);

  // Kept and sent by the outbox (FR-M11-08): the screen moves on at once, and
  // the step's own line says whether the server has it yet.
  const move = (
    to: IncidentStatus,
    extra: { guard_outcome?: GuardOutcome; rejection_reason?: RejectionReason } = {},
  ) => {
    if (!a) return;
    submit({ kind: 'transition', incident_id: a.incident_id, to, ...extra });
    setSheet(null);
    if (to === 'VERIFIED' || to === 'RESOLVED') router.replace('/(guard)');
  };

  if (!a) {
    return (
      <Screen>
        <Button label={t('common.back')} variant="quiet" onPress={() => router.back()} />
        <Txt tone="muted">{all.isLoading ? t('incident.loading') : t('incident.gone')}</Txt>
      </Screen>
    );
  }

  const status = shownStatus(outbox, a.incident_id, a.status);
  // While a step is on its way the server's list is for the old status; offer
  // only what follows the step taken.
  const allowed = new Set(status === a.status ? a.allowed_transitions : (NEXT[status] ?? []));
  const mine = outbox.filter((e) => e.kind === 'transition' && e.incident_id === a.incident_id);
  const latest = mine[mine.length - 1];
  const detected = new Date(a.detection_time);
  const clock = `${String(detected.getHours()).padStart(2, '0')}:${String(detected.getMinutes()).padStart(2, '0')}`;
  const what = whatOf(tx, a);

  return (
    <Screen>
      <View style={styles.top}>
        <Button label={`‹ ${t('common.back')}`} variant="quiet" onPress={() => router.back()} />
      </View>

      <View style={{ gap: 8 }}>
        <Txt size={size.display} weight="700" role="header">
          {what}
        </Txt>
        <View style={styles.row}>
          <PriorityTag priority={a.priority} />
          <Txt size={size.label} tone="muted">
            {tx(`source.${a.source}`, a.source)}
          </Txt>
        </View>
        <Txt weight="600">{tx(`status.${status}`, status)}</Txt>
      </View>

      <Card>
        <Label>{t('incident.where')}</Label>
        <Txt size={20} weight="600">
          {a.camera_name ?? '—'}
        </Txt>
        {a.camera_area && a.camera_area !== a.camera_name ? <Txt tone="muted">{a.camera_area}</Txt> : null}
        <Label>{t('incident.reported')}</Label>
        <Txt>
          {clock} · {ago(t, a.detection_time)}
        </Txt>
      </Card>

      <View style={[styles.map, { borderColor: p.line }]} accessibilityLabel={t('incident.map')}>
        <IncidentMap
          latitude={a.lat ?? undefined}
          longitude={a.lng ?? undefined}
          title={what}
          description={a.camera_name ?? undefined}
        />
      </View>

      {latest ? <StateLine entry={latest} /> : null}

      {sheet === null ? (
        <View style={{ gap: 10 }}>
          {status === 'DISPATCHED' && allowed.has('ACKNOWLEDGED') ? (
            <Button label={t('action.accept')} variant="primary" big onPress={() => move('ACKNOWLEDGED')} />
          ) : null}
          {status === 'ACKNOWLEDGED' && allowed.has('ON_SCENE') ? (
            <Button label={t('action.onScene')} variant="primary" big onPress={() => move('ON_SCENE')} />
          ) : null}
          {status === 'ON_SCENE' && allowed.has('RESOLVED') ? (
            <Button label={t('action.resolve')} variant="primary" big onPress={() => setSheet('resolve')} />
          ) : null}
          {allowed.has('VERIFIED') ? (
            <Button label={t('action.decline')} onPress={() => setSheet('decline')} />
          ) : null}
        </View>
      ) : null}

      {sheet === 'decline' ? (
        <Card>
          <Txt size={18} weight="600" role="header">
            {t('decline.title')}
          </Txt>
          <Choice
            label={t('decline.title')}
            options={REASONS.map((r) => ({ value: r, label: t(`decline.${r}`) }))}
            value={reason}
            onChange={(v) => setReason(v as RejectionReason)}
          />
          <Button
            label={t('decline.confirm')}
            variant="primary"
            big
            disabled={!reason}

            onPress={() => reason && move('VERIFIED', { rejection_reason: reason })}
          />
          <Button label={t('common.cancel')} variant="quiet" onPress={() => setSheet(null)} />
        </Card>
      ) : null}

      {sheet === 'resolve' ? (
        <Card>
          <Txt size={18} weight="600" role="header">
            {t('outcome.title')}
          </Txt>
          <Choice
            label={t('outcome.title')}
            options={OUTCOMES.map((o) => ({ value: o, label: t(`outcome.${o}`) }))}
            value={outcome}
            onChange={(v) => setOutcome(v as GuardOutcome)}
          />
          <Button
            label={t('outcome.confirm')}
            variant="primary"
            big
            disabled={!outcome}

            onPress={() => outcome && move('RESOLVED', { guard_outcome: outcome })}
          />
          <Button label={t('common.cancel')} variant="quiet" onPress={() => setSheet(null)} />
        </Card>
      ) : null}
    </Screen>
  );
}

const styles = StyleSheet.create({
  top: { flexDirection: 'row' },
  row: { flexDirection: 'row', alignItems: 'center', gap: 10 },
  map: { height: 200, borderWidth: 1, borderRadius: size.radius, overflow: 'hidden' },
});
