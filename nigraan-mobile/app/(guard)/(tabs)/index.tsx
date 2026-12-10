/**
 * The guard's home (FR-M11-03; F3, scene 5): whether the phone is connected,
 * the duty toggle, the assignment in hand, and the others open.
 *
 * Going on duty takes a position at once and then one every 30 seconds
 * (FR-M11-11); going off duty stops them, and the server forgets the last one.
 * "On scene" is not a toggle: it follows the assignment, set by "I am on scene"
 * and cleared by resolving it.
 */

import { Ionicons } from '@expo/vector-icons';
import * as Location from 'expo-location';
import { useRouter } from 'expo-router';
import React, { useState } from 'react';
import { RefreshControl, ScrollView, StyleSheet, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';

import { AssignmentRow } from '../../../components/AssignmentRow';
import { LookoutCard } from '../../../components/LookoutCard';
import { PartitionBanner } from '../../../components/Notices';
import { OutboxCard } from '../../../components/OutboxCard';
import { Avatar, Button, Card, IconTile, Label, Pill, PriorityTag, Txt } from '../../../components/ui';
import { useAssignmentsQuery, useDutyQuery, useLookoutsQuery } from '../../../lib/api';
import { ago, useT, whatOf } from '../../../lib/i18n';
import { currentFix, useGpsReporting } from '../../../lib/location';
import { shownDuty, submit, useOutbox } from '../../../lib/outbox';
import { useLink } from '../../../lib/realtime';
import { useAppSelector } from '../../../lib/store';
import { priorityColour, size, tint, usePalette } from '../../../lib/theme';

const RANK: Record<string, number> = { CRITICAL: 0, HIGH: 1, MEDIUM: 2, LOW: 3 };

export default function Home() {
  const { t, tx } = useT();
  const p = usePalette();
  const router = useRouter();
  const user = useAppSelector((s) => s.auth.user);
  const link = useLink();
  const duty = useDutyQuery(undefined, { pollingInterval: 60_000 });
  const assignments = useAssignmentsQuery({ activeOnly: true }, { pollingInterval: 30_000 });
  const lookouts = useLookoutsQuery(undefined, { pollingInterval: 20_000 });
  const outbox = useOutbox();
  const [busy, setBusy] = useState(false);

  // What the guard last chose shows at once, sent or still on its way.
  const status = shownDuty(outbox, duty.data?.duty_status ?? 'OFF_DUTY');
  // Not known until the server answers, or the guard has chosen on this phone:
  // shown as "off duty" before that, a guard already on duty who tapped in the
  // first second took himself off it.
  const dutyKnown = duty.data !== undefined || outbox.some((e) => e.kind === 'duty');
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

  // Green is the console's "working"; amber that something needs a look.
  const linkColour = link === 'live' ? p.healthy : link === 'connecting' ? p.inkMuted : p.high;
  const dutyColour = status === 'ON_SCENE' ? p.action : onDuty ? p.action : p.lineStrong;
  const accent = current ? priorityColour(p, current.priority) : undefined;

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
              lookouts.refetch();
            }}
            tintColor={p.action}
          />
        }
      >
        <View style={styles.header}>
          <Avatar name={user?.full_name ?? ''} />
          <View style={{ flex: 1 }}>
            <Txt size={20} weight="700" role="header" numberOfLines={1}>
              {user?.full_name ?? ''}
            </Txt>
            <Txt size={size.label} tone="muted">
              {user?.badge_number}
            </Txt>
          </View>
          <View accessibilityLiveRegion="polite">
            <Pill colour={linkColour} label={t(`link.${link}`)} />
          </View>
        </View>
        {link !== 'live' && link !== 'connecting' ? <Txt tone="high">{t('link.offline')}</Txt> : null}
        <PartitionBanner />
        <OutboxCard />

        <Card accent={dutyColour} style={onDuty ? { backgroundColor: tint(p.action, 0.06) } : null}>
          <View style={styles.dutyHead}>
            <IconTile
              name={status === 'ON_SCENE' ? 'location' : onDuty ? 'shield-checkmark' : 'moon-outline'}
              colour={onDuty ? p.action : p.inkMuted}
            />
            <View style={{ flex: 1 }}>
              <Label>{t('duty.title')}</Label>
              <Txt size={20} weight="700">
                {dutyKnown ? t(`duty.${status}`) : t('incident.loading')}
              </Txt>
            </View>
          </View>
          <Txt size={size.label} tone="muted">
            {status === 'ON_SCENE' ? t('duty.sceneNote') : onDuty ? t('duty.onNote') : t('duty.offNote')}
          </Txt>
          {gps === 'denied' ? <Txt tone="high">{t('gps.denied')}</Txt> : null}
          {status !== 'ON_SCENE' ? (
            <Button
              label={onDuty ? t('duty.goOff') : t('duty.goOn')}
              variant={onDuty ? 'secondary' : 'primary'}
              icon={onDuty ? 'pause-circle-outline' : 'play-circle-outline'}
              busy={busy || !dutyKnown}
              onPress={toggle}
              testID="duty-toggle"
            />
          ) : null}
        </Card>

        <View style={{ gap: 10 }}>
          <Label>{t('home.assignment')}</Label>
          {current ? (
            <Card
              accent={accent}
              style={
                current.priority === 'CRITICAL' ? { borderColor: p.critical } : { borderColor: p.lineStrong }
              }
            >
              <View style={styles.cardHead}>
                <Txt size={size.display} weight="700" style={{ flexShrink: 1 }}>
                  {whatOf(tx, current)}
                </Txt>
                <PriorityTag priority={current.priority} />
              </View>
              <View style={styles.meta}>
                <Ionicons name="location-outline" size={18} color={p.inkMuted} />
                <Txt size={17} weight="600" style={{ flexShrink: 1 }}>
                  {current.camera_name ?? ''}
                </Txt>
                {current.camera_area && current.camera_area !== current.camera_name ? (
                  <Txt tone="muted" style={{ flexShrink: 1 }}>
                    {current.camera_area}
                  </Txt>
                ) : null}
              </View>
              <View style={styles.meta}>
                <Ionicons name="time-outline" size={18} color={p.inkMuted} />
                <Txt size={size.label} tone="muted">
                  {tx(`status.${current.status}`, current.status)} · {ago(t, current.detection_time)}
                </Txt>
              </View>
              <Button
                label={t('home.open')}
                variant="primary"
                big
                icon="navigate-circle-outline"
                onPress={() =>
                  router.push({ pathname: '/incident/[id]', params: { id: current.incident_id } })
                }
              />
            </Card>
          ) : (
            <Card style={styles.quiet}>
              <IconTile name="shield-checkmark-outline" colour={p.inkMuted} />
              <Txt size={18} weight="700">
                {t('home.quiet')}
              </Txt>
              <Txt tone="muted" style={{ textAlign: 'center' }}>
                {t('home.none')}
              </Txt>
            </Card>
          )}
        </View>

        {onDuty && (lookouts.data ?? []).length > 0 ? (
          <View style={{ gap: 8 }}>
            {(lookouts.data ?? []).map((l) => (
              <LookoutCard key={l.incident_id} lookout={l} />
            ))}
          </View>
        ) : null}

        {open.length > 1 ? (
          <View style={{ gap: 10 }}>
            <Label>{t('home.alsoOpen')}</Label>
            <View style={{ gap: 8 }}>
              {open.slice(1).map((a) => (
                <AssignmentRow key={a.incident_id} a={a} />
              ))}
            </View>
          </View>
        ) : null}
      </ScrollView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  body: { padding: size.gutter, gap: 18, paddingBottom: 32 },
  header: { flexDirection: 'row', alignItems: 'center', gap: 12, paddingTop: 4 },
  dutyHead: { flexDirection: 'row', alignItems: 'center', gap: 12 },
  cardHead: { flexDirection: 'row', alignItems: 'flex-start', justifyContent: 'space-between', gap: 12 },
  meta: { flexDirection: 'row', alignItems: 'center', gap: 8, flexWrap: 'wrap' },
  quiet: { alignItems: 'center', paddingVertical: 24, gap: 8 },
});
