/**
 * Everything assigned to this guard (FR-M11-13; F5, scene 6): status tabs,
 * a search over what and where, pull to refresh, and more on request, twenty
 * at a time up to the server's hundred.
 */

import { Ionicons } from '@expo/vector-icons';
import React, { useMemo, useState } from 'react';
import { RefreshControl, ScrollView, StyleSheet, TextInput, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';

import { AssignmentRow } from '../../../components/AssignmentRow';
import { Button, Card, IconTile, ScreenHeader, Segmented, Txt } from '../../../components/ui';
import { useAssignmentsQuery } from '../../../lib/api';
import { useT, whatOf } from '../../../lib/i18n';
import { size, usePalette } from '../../../lib/theme';

type Filter = 'all' | 'open' | 'closed';

const OPEN = new Set(['DISPATCHED', 'ACKNOWLEDGED', 'ON_SCENE']);
const PAGE = 20;
const MAX = 100;

export default function History() {
  const { t, tx } = useT();
  const p = usePalette();
  const [limit, setLimit] = useState(PAGE);
  const [filter, setFilter] = useState<Filter>('all');
  const [search, setSearch] = useState('');
  const all = useAssignmentsQuery({ activeOnly: false, limit });
  const loaded = all.data ?? [];

  const shown = useMemo(() => {
    const term = search.trim().toLowerCase();
    return loaded.filter((a) => {
      if (filter === 'open' && !OPEN.has(a.status)) return false;
      if (filter === 'closed' && OPEN.has(a.status)) return false;
      if (!term) return true;
      return [whatOf(tx, a), a.camera_name ?? '', a.camera_area ?? ''].some((s) =>
        s.toLowerCase().includes(term),
      );
    });
  }, [loaded, filter, search, tx]);

  return (
    <SafeAreaView style={{ flex: 1, backgroundColor: p.canvas }} edges={['top']}>
      <ScreenHeader title={t('history.title')} />
      <ScrollView
        contentContainerStyle={styles.body}
        keyboardShouldPersistTaps="handled"
        refreshControl={
          <RefreshControl refreshing={all.isFetching} onRefresh={all.refetch} tintColor={p.action} />
        }
      >
        <Segmented<Filter>
          value={filter}
          onChange={setFilter}
          options={[
            { value: 'all', label: t('history.all') },
            { value: 'open', label: t('history.open') },
            { value: 'closed', label: t('history.closed') },
          ]}
        />
        <View style={[styles.search, { borderColor: p.lineStrong, backgroundColor: p.raised }]}>
          <Ionicons name="search" size={18} color={p.inkMuted} />
          <TextInput
            value={search}
            onChangeText={setSearch}
            placeholder={t('history.search')}
            placeholderTextColor={p.inkMuted}
            accessibilityLabel={t('history.search')}
            style={{ flex: 1, minHeight: size.touch, fontSize: size.body, color: p.ink }}
          />
        </View>
        {shown.length === 0 && !all.isLoading ? (
          <Card style={styles.empty}>
            <IconTile name="file-tray-outline" colour={p.inkMuted} />
            <Txt tone="muted" style={{ textAlign: 'center' }}>
              {t('history.empty')}
            </Txt>
          </Card>
        ) : null}
        <View style={{ gap: 8 }}>
          {shown.map((a) => (
            <AssignmentRow key={a.incident_id} a={a} />
          ))}
        </View>
        {loaded.length >= limit && limit < MAX ? (
          <Button
            label={t('history.more')}
            icon="chevron-down"
            busy={all.isFetching}
            onPress={() => setLimit((n) => Math.min(n + PAGE, MAX))}
          />
        ) : null}
      </ScrollView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  body: { paddingHorizontal: size.gutter, paddingBottom: 32, gap: 14 },
  search: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 10,
    borderWidth: 1,
    borderRadius: size.radius,
    paddingHorizontal: 12,
  },
  empty: { alignItems: 'center', paddingVertical: 24, gap: 8 },
});
