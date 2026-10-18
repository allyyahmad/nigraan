/**
 * The guard's home (FR-M11-03; F3, scene 5): whether the phone is connected,
 * the duty toggle, the assignment in hand, and the others open.
 *
 * Going on duty takes a position at once and then one every 30 seconds
 * (FR-M11-11); going off duty stops them, and the server forgets the last one.
 * "On scene" is not a toggle: it follows the assignment, set by "I am on scene"
 * and cleared by resolving it.
 */

import React, { useState } from 'react';
import { RefreshControl, ScrollView, StyleSheet, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';

import { AssignmentRow } from '../../components/AssignmentRow';
import { PartitionBanner } from '../../components/Notices';
import { OutboxCard } from '../../components/OutboxCard';
import { Button, Card, Label, PriorityTag, StateDot, Txt } from '../../components/ui';
import { useAssignmentsQuery, useDutyQuery } from '../../lib/api';
import { ago, placeLine, useT, whatOf } from '../../lib/i18n';
import { currentFix, useGpsReporting } from '../../lib/location';
import { shownDuty, submit, useOutbox } from '../../lib/outbox';
import { useLink } from '../../lib/realtime';
import { useAppSelector } from '../../lib/store';
import { size, usePalette } from '../../lib/theme';
import { useRouter } from 'expo-router';
import * as Location from 'expo-location';

const RANK: Record<string, number> = { CRITICAL: 0, HIGH: 1, MEDIUM: 2, LOW: 3 };

export default function Home() {
  const { t, tx } = useT();
  const p = usePalette();
  const router = useRouter();
  const user = useAppSelector((s) => s.auth.user);
  const link = useLink();
  const duty = useDutyQuery(undefined, { pollingInterval: 60_000 });
  const assignments = useAssignmentsQuery({ activeOnly: true }, { pollingInterval: 30_000 });
  const outbox = useOutbox();
  const [busy, setBusy] = useState(false);

  // What the guard last chose shows at once, sent or still on its way.
  const status = shownDuty(outbox, duty.data?.duty_status ?? 'OFF_DUTY');
  const onDuty = status !== 'OFF_DUTY';
  const gps = useGpsReporting(onDuty);

  const open = [...(assignments.data ?? [])].sort(
    (a, b) =>
      (RANK[a.priority] ?? 9) - (RANK[b.priority] ?? 9) || b.detection_time.localeCompare(a.detection_time),
  );
  const current = open[0];

  const toggle = async () => {
    if (onDuty) {
      submit({ kind: 'duty', status: 'OFF_DUTY' });
      return;
    }
    setBusy(true);
    await Location.requestForegroundPermissionsAsync().catch(() => undefined);
    const fix = await currentFix();
    setBusy(false);
    submit({ kind: 'duty', status: 'ON_DUTY', ...(fix ?? {}) });
  };

  const linkColour = link === 'live' ? p.healthy : link === 'connecting' ? p.medium : p.inkMuted;

  return (
    <SafeAreaView style={{ flex: 1, backgroundColor: p.canvas }} edges={['top']}>
      <ScrollView
        contentContainerStyle={styles.body}
        refreshControl={
          <RefreshControl
            refreshing={assignments.isFetching && !assignments.isLoading}
            onRefresh={() => {
              assignments.refetch();
              duty.refetch();
            }}
            tintColor={p.ink}
          />
        }
      >
        <View style={styles.header}>
          <View style={{ flex: 1 }}>
            <Txt size={size.title} weight="600" role="header">
              {user?.full_name ?? ''}
            </Txt>
            <Txt size={size.label} tone="muted">
              {user?.badge_number}
            </Txt>
          </View>
          <View accessibilityLiveRegion="polite">
            <StateDot colour={linkColour} label={t(`link.${link}`)} />
          </View>
        </View>
        {link !== 'live' && link !== 'connecting' ? <Txt tone="high">{t('link.offline')}</Txt> : null}
        <PartitionBanner />
        <OutboxCard />

        <Card>
          <Label>{t('duty.title')}</Label>
          <StateDot
            colour={status === 'ON_SCENE' ? p.ink : onDuty ? p.healthy : p.inkMuted}
            label={t(`duty.${status}`)}
          />
          <Txt size={size.label} tone="muted">
            {status === 'ON_SCENE' ? t('duty.sceneNote') : onDuty ? t('duty.onNote') : t('duty.offNote')}
          </Txt>
          {gps === 'denied' ? <Txt tone="high">{t('gps.denied')}</Txt> : null}
          {status !== 'ON_SCENE' ? (
            <Button
              label={onDuty ? t('duty.goOff') : t('duty.goOn')}
              variant={onDuty ? 'secondary' : 'primary'}
              busy={busy}
              onPress={toggle}
              testID="duty-toggle"
            />
          ) : null}
        </Card>

        <View style={{ gap: 8 }}>
          <Label>{t('home.assignment')}</Label>
          {current ? (
            <Card style={{ borderColor: current.priority === 'CRITICAL' ? p.critical : p.lineStrong }}>
              <View style={styles.cardHead}>
                <Txt size={size.display} weight="700" style={{ flexShrink: 1 }}>
                  {whatOf(tx, current)}
                </Txt>
                <PriorityTag priority={current.priority} />
              </View>
              <Txt size={18}>{placeLine(current.camera_name, current.camera_area)}</Txt>
              <Txt size={size.label} tone="muted">
                {tx(`status.${current.status}`, current.status)} · {ago(t, current.detection_time)}
              </Txt>
              <Button
                label={t('home.open')}
                variant="primary"
                big
                onPress={() =>
                  router.push({ pathname: '/incident/[id]', params: { id: current.incident_id } })
                }
              />
            </Card>
          ) : (
            <Card>
              <Txt tone="muted">{t('home.none')}</Txt>
            </Card>
          )}
        </View>

        {open.length > 1 ? (
          <View>
            {open.slice(1).map((a) => (
              <AssignmentRow key={a.incident_id} a={a} />
            ))}
          </View>
        ) : null}
      </ScrollView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  body: { padding: size.gutter, gap: 16, paddingBottom: 32 },
  header: { flexDirection: 'row', alignItems: 'center', gap: 12 },
  cardHead: { flexDirection: 'row', alignItems: 'flex-start', justifyContent: 'space-between', gap: 12 },
});
