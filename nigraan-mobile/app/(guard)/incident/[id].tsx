/**
 * One assignment (FR-M11-04 to -06; F3, scene 5): what, where, since when,
 * how far the response has got, a map of the place with directions to it, and
 * the next step, one large button pinned at the bottom of the screen.
 *
 * - **Assigned**: Accept, or Cannot go with a bounded reason, which returns it
 *   to the control room for someone else (FR-M06-17).
 * - **On the way**: I am on scene.
 * - **On scene**: Resolve, saying what was found (FR-M11-06), the only ground
 *   truth the system ever receives from the field.
 *
 * The reason and the finding are chosen on a sheet from the bottom, with the
 * confirmation on the same sheet: below the map they sat under the tab bar.
 *
 * Which steps are offered comes from the server (`allowed_transitions`), so
 * the app keeps no copy of the state machine to drift. A step goes through the
 * outbox (FR-M11-08, -09): the screen moves on at once, and the step's own
 * line says whether the server has it yet.
 */

import { Ionicons } from '@expo/vector-icons';
import { useLocalSearchParams, useRouter } from 'expo-router';
import React, { useEffect, useMemo, useState } from 'react';
import { Linking, StyleSheet, View } from 'react-native';

import { IncidentMap } from '../../../components/IncidentMap';
import { StateLine } from '../../../components/OutboxCard';
import {
  BottomSheet,
  Button,
  Card,
  Choice,
  Label,
  PriorityTag,
  Screen,
  ScreenHeader,
  Stepper,
  Txt,
} from '../../../components/ui';
import { useAssignmentsQuery } from '../../../lib/api';
import { ago, useT, whatOf } from '../../../lib/i18n';
import { shownStatus, submit, useOutbox } from '../../../lib/outbox';
import { priorityColour, size, usePalette } from '../../../lib/theme';
import type { GuardOutcome, IncidentStatus, RejectionReason } from '../../../types';

const REASONS: RejectionReason[] = ['ALREADY_ENGAGED', 'TOO_FAR', 'NEEDS_BACKUP', 'OFF_DUTY', 'OTHER'];
const OUTCOMES: GuardOutcome[] = ['REAL_INCIDENT', 'NOTHING_FOUND', 'ALREADY_RESOLVED'];

/** The guard's half of the response, in order, for the progress line. */
const STEPS: IncidentStatus[] = ['DISPATCHED', 'ACKNOWLEDGED', 'ON_SCENE', 'RESOLVED'];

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
  // A dispatch opened the moment it arrives is not in the cached list yet: ask for the list again,
  // and say "no longer yours" only if it is still missing from a fresh answer.
  const [askedAgain, setAskedAgain] = useState<string | null>(null);
  useEffect(() => {
    if (!a && id && askedAgain !== id && !all.isFetching) {
      setAskedAgain(id);
      void all.refetch();
    }
  }, [a, id, askedAgain, all]);
  const confirmedGone = askedAgain === id && !all.isFetching && !all.isLoading;
  // Opened from a push notification there is nothing behind it: go home.
  const back = () => (router.canGoBack() ? router.back() : router.replace('/(guard)/(tabs)'));

  const move = (
    to: IncidentStatus,
    extra: { guard_outcome?: GuardOutcome; rejection_reason?: RejectionReason } = {},
  ) => {
    if (!a) return;
    submit({ kind: 'transition', incident_id: a.incident_id, to, ...extra });
    setSheet(null);
    if (to === 'VERIFIED' || to === 'RESOLVED') router.replace('/(guard)/(tabs)');
  };

  if (!a) {
    return (
      <Screen header={<ScreenHeader title={t('incident.loading')} onBack={back} />}>
        <Txt tone="muted">{confirmedGone ? t('incident.gone') : t('incident.loading')}</Txt>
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
  const step = STEPS.indexOf(status);
  const hasPlace = a.lat != null && a.lng != null;

  const canAccept = status === 'DISPATCHED' && allowed.has('ACKNOWLEDGED');
  const canArrive = status === 'ACKNOWLEDGED' && allowed.has('ON_SCENE');
  const canResolve = status === 'ON_SCENE' && allowed.has('RESOLVED');
  const canDecline = allowed.has('VERIFIED');
  // The next step, always in reach. None while a sheet is open: its
  // confirmation is then the one button, as there is one "Resolve" at a time.
  const actions =
    sheet === null && (canAccept || canArrive || canResolve || canDecline) ? (
      <>
        {canAccept ? (
          <Button
            label={t('action.accept')}
            variant="primary"
            big
            icon="checkmark-circle-outline"
            onPress={() => move('ACKNOWLEDGED')}
          />
        ) : null}
        {canArrive ? (
          <Button
            label={t('action.onScene')}
            variant="primary"
            big
            icon="location-outline"
            onPress={() => move('ON_SCENE')}
          />
        ) : null}
        {canResolve ? (
          <Button
            label={t('action.resolve')}
            variant="primary"
            big
            icon="flag-outline"
            onPress={() => setSheet('resolve')}
          />
        ) : null}
        {canDecline ? (
          <Button
            label={t('action.decline')}
            icon="return-up-back-outline"
            onPress={() => setSheet('decline')}
          />
        ) : null}
      </>
    ) : undefined;

  return (
    <Screen header={<ScreenHeader title={what} onBack={back} />} footer={actions}>
      <Card accent={priorityColour(p, a.priority)}>
        <View style={styles.row}>
          <PriorityTag priority={a.priority} />
          <Txt size={size.label} tone="muted">
            {tx(`source.${a.source}`, a.source)}
          </Txt>
        </View>
        <Txt size={22} weight="700" tone="action">
          {tx(`status.${status}`, status)}
        </Txt>
      </Card>

      {step >= 0 ? (
        <Card>
          <Label>{t('incident.progress')}</Label>
          <Stepper
            current={step}
            steps={[t('step.assigned'), t('step.onTheWay'), t('step.onScene'), t('step.resolved')]}
          />
        </Card>
      ) : null}

      <Card>
        <View style={styles.row}>
          <Ionicons name="location-outline" size={20} color={p.inkMuted} />
          <View style={{ flex: 1 }}>
            <Label>{t('incident.where')}</Label>
            <Txt size={19} weight="700">
              {a.camera_name ?? ''}
            </Txt>
            {a.camera_area && a.camera_area !== a.camera_name ? (
              <Txt tone="muted">{a.camera_area}</Txt>
            ) : null}
          </View>
        </View>
        <View style={[styles.row, { marginTop: 4 }]}>
          <Ionicons name="time-outline" size={20} color={p.inkMuted} />
          <View style={{ flex: 1 }}>
            <Label>{t('incident.reported')}</Label>
            <Txt>
              {clock} · {ago(t, a.detection_time)}
            </Txt>
          </View>
        </View>
      </Card>

      <View style={[styles.map, { borderColor: p.line }]} accessibilityLabel={t('incident.map')}>
        <IncidentMap
          latitude={a.lat ?? undefined}
          longitude={a.lng ?? undefined}
          title={what}
          description={a.camera_name ?? undefined}
        />
      </View>
      {hasPlace ? (
        <Button
          label={t('incident.directions')}
          icon="navigate-outline"
          onPress={() =>
            void Linking.openURL(`https://www.google.com/maps/dir/?api=1&destination=${a.lat},${a.lng}`)
          }
        />
      ) : null}

      {latest ? <StateLine entry={latest} /> : null}

      <BottomSheet open={sheet === 'decline'} title={t('decline.title')} onClose={() => setSheet(null)}>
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
      </BottomSheet>

      <BottomSheet open={sheet === 'resolve'} title={t('outcome.title')} onClose={() => setSheet(null)}>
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
      </BottomSheet>
    </Screen>
  );
}

const styles = StyleSheet.create({
  row: { flexDirection: 'row', alignItems: 'center', gap: 10 },
  map: { height: 200, borderWidth: 1, borderRadius: size.card, overflow: 'hidden' },
});
