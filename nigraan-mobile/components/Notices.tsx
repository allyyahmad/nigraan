/**
 * What the guard must know whatever screen they are on (F4, scenes 3 and 4):
 * the estate's internet is down (NFR-PART-3), and a colleague pressed panic
 * (FR-M11-07a).
 */

import React from 'react';
import { StyleSheet, View } from 'react-native';

import { useSystemStatusQuery } from '../lib/api';
import { useT } from '../lib/i18n';
import { clearHelp, useHelp } from '../lib/realtime';
import { size, usePalette } from '../lib/theme';
import { Button, Txt } from './ui';

export function PartitionBanner() {
  const { t } = useT();
  const p = usePalette();
  const status = useSystemStatusQuery(undefined, { pollingInterval: 60_000 });
  if (status.data?.uplink.state !== 'down') return null;
  return (
    <View
      accessibilityRole="alert"
      testID="partition-banner"
      style={[styles.banner, { backgroundColor: p.panel, borderColor: p.lineStrong }]}
    >
      <View style={[styles.bar, { backgroundColor: p.inkMuted }]} />
      <View style={{ flex: 1, gap: 2 }}>
        <Txt weight="600">{t('partition.title')}</Txt>
        <Txt size={size.label} tone="muted">
          {t('partition.body')}
        </Txt>
      </View>
    </View>
  );
}

export function HelpAlert() {
  const help = useHelp();
  const { t } = useT();
  const p = usePalette();
  if (!help) return null;
  return (
    <View
      style={[StyleSheet.absoluteFill, styles.scrim, { backgroundColor: `${p.video}cc` }]}
      accessibilityViewIsModal
    >
      <View
        accessibilityRole="alert"
        testID="help-alert"
        style={[styles.sheet, { backgroundColor: p.critical }]}
      >
        <Txt size={size.display} weight="700" style={{ color: p.onCritical }}>
          {t('help.title')}
        </Txt>
        <Txt size={18} style={{ color: p.onCritical }}>
          {t('help.body', { name: help.raised_by ?? t('help.someone') })}
        </Txt>
        {help.camera_name ? (
          <Txt size={20} weight="600" style={{ color: p.onCritical }}>
            {help.camera_name}
          </Txt>
        ) : null}
        <Button label={t('help.ok')} variant="primary" big onPress={clearHelp} />
      </View>
    </View>
  );
}

const styles = StyleSheet.create({
  banner: {
    flexDirection: 'row',
    gap: 12,
    borderWidth: 1,
    borderRadius: size.radius,
    padding: 12,
    overflow: 'hidden',
  },
  bar: { width: 3, alignSelf: 'stretch', borderRadius: 2 },
  scrim: { zIndex: 15, justifyContent: 'center' },
  sheet: { margin: size.gutter, padding: 20, gap: 12, borderRadius: size.radius },
});
