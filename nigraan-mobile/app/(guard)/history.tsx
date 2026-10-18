/**
 * Everything assigned to this guard (FR-M11-13; F5, scene 6): status tabs,
 * a search over what and where, pull to refresh, and more on request, twenty
 * at a time up to the server's hundred.
 */

import React, { useMemo, useState } from 'react';
import { Pressable, RefreshControl, ScrollView, Text, TextInput, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';

import { AssignmentRow } from '../../components/AssignmentRow';
import { Button, Txt } from '../../components/ui';
import { useAssignmentsQuery } from '../../lib/api';
import { useT, whatOf, type Key } from '../../lib/i18n';
import { size, usePalette } from '../../lib/theme';

type Filter = 'all' | 'open' | 'closed';

const OPEN = new Set(['DISPATCHED', 'ACKNOWLEDGED', 'ON_SCENE']);
const PAGE = 20;
const MAX = 100;

const TABS: { id: Filter; key: Key }[] = [
  { id: 'all', key: 'history.all' },
  { id: 'open', key: 'history.open' },
  { id: 'closed', key: 'history.closed' },
];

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
      <ScrollView
        contentContainerStyle={{ padding: size.gutter, gap: 12 }}
        refreshControl={
          <RefreshControl refreshing={all.isFetching} onRefresh={all.refetch} tintColor={p.ink} />
        }
      >
        <Txt size={size.title} weight="600" role="header">
          {t('history.title')}
        </Txt>
        <View accessibilityRole="tablist" style={{ flexDirection: 'row', gap: 8 }}>
          {TABS.map((tab) => {
            const on = filter === tab.id;
            return (
              <Pressable
                key={tab.id}
                accessibilityRole="tab"
                accessibilityState={{ selected: on }}
                onPress={() => setFilter(tab.id)}
                style={{
                  flex: 1,
                  minHeight: size.touch,
                  borderRadius: size.radius,
                  borderWidth: 1,
                  borderColor: p.lineStrong,
                  backgroundColor: on ? p.ink : 'transparent',
                  alignItems: 'center',
                  justifyContent: 'center',
                }}
              >
                <Text style={{ color: on ? p.canvas : p.ink, fontSize: size.label, fontWeight: '600' }}>
                  {t(tab.key)}
                </Text>
              </Pressable>
            );
          })}
        </View>
        <TextInput
          value={search}
          onChangeText={setSearch}
          placeholder={t('history.search')}
          placeholderTextColor={p.inkMuted}
          accessibilityLabel={t('history.search')}
          style={{
            minHeight: size.touch,
            borderWidth: 1,
            borderRadius: size.radius,
            paddingHorizontal: 12,
            fontSize: size.body,
            color: p.ink,
            borderColor: p.lineStrong,
            backgroundColor: p.raised,
          }}
        />
        {shown.length === 0 && !all.isLoading ? <Txt tone="muted">{t('history.empty')}</Txt> : null}
        <View>
          {shown.map((a) => (
            <AssignmentRow key={a.incident_id} a={a} />
          ))}
        </View>
        {loaded.length >= limit && limit < MAX ? (
          <Button
            label={t('history.more')}
            busy={all.isFetching}
            onPress={() => setLimit((n) => Math.min(n + PAGE, MAX))}
          />
        ) : null}
      </ScrollView>
    </SafeAreaView>
  );
}
