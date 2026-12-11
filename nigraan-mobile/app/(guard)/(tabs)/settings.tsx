/**
 * Settings: language, fingerprint sign-in, notifications, the server's
 * address, sign out. Notifications says in words whether push reaches this
 * phone, and why not when it does not (`lib/push.ts`).
 *
 * Signing out takes the guard off duty first, so the map does not keep a
 * guard who has gone home, and forgets this phone's push address, so the next
 * guard to use it does not receive this one's assignments.
 */

import { useRouter } from 'expo-router';
import React, { useEffect, useState } from 'react';
import { Linking, StyleSheet, Switch, TextInput, View } from 'react-native';

import {
  Avatar,
  Button,
  Group,
  LanguageSwitch,
  Row,
  Screen,
  ScreenHeader,
  Txt,
} from '../../../components/ui';
import { usePushTokenMutation, useSetDutyMutation } from '../../../lib/api';
import { signedOut } from '../../../lib/authSlice';
import { biometricAvailable, biometricChosen, chooseBiometric } from '../../../lib/biometric';
import { useT } from '../../../lib/i18n';
import { clearOutbox } from '../../../lib/outbox';
import { usePushState } from '../../../lib/push';
import { getServerUrl, normaliseServerUrl, setServerUrl } from '../../../lib/serverUrl';
import { signOut } from '../../../lib/session';
import { useAppDispatch, useAppSelector } from '../../../lib/store';
import { size, usePalette } from '../../../lib/theme';

export default function Settings() {
  const { t } = useT();
  const p = usePalette();
  const router = useRouter();
  const dispatch = useAppDispatch();
  const user = useAppSelector((s) => s.auth.user);
  const [setDuty] = useSetDutyMutation();
  const [registerPush] = usePushTokenMutation();
  const [hasBio, setHasBio] = useState(false);
  const [bio, setBio] = useState(false);
  const [server, setServer] = useState('');
  const [busy, setBusy] = useState(false);
  const push = usePushState();

  useEffect(() => {
    biometricAvailable().then(setHasBio);
    biometricChosen().then(setBio);
    getServerUrl().then(setServer);
  }, []);

  const leave = async () => {
    setBusy(true);
    await Promise.allSettled([
      setDuty({ status: 'OFF_DUTY' }).unwrap(),
      registerPush({ token: null }).unwrap(),
    ]);
    await signOut();
    // The next guard on this phone must not send this one's steps.
    clearOutbox();
    dispatch(signedOut());
    router.replace('/(auth)/login');
  };

  return (
    <Screen header={<ScreenHeader title={t('settings.title')} />}>
      <Group title={t('settings.language')}>
        <View style={{ padding: 12 }}>
          <LanguageSwitch />
        </View>
      </Group>

      <Group title={t('settings.phone')}>
        <Row
          icon="finger-print"
          title={t('settings.biometric')}
          detail={hasBio ? undefined : t('settings.biometricNone')}
          right={
            hasBio ? (
              <Switch
                value={bio}
                onValueChange={async (on) => {
                  setBio(on);
                  await chooseBiometric(on);
                }}
                trackColor={{ true: p.action, false: p.line }}
                accessibilityLabel={t('settings.biometric')}
              />
            ) : undefined
          }
        />
        <Row icon="notifications-outline" title={t('settings.push')} detail={t(`push.${push}`)}>
          {push === 'denied' ? (
            <Button label={t('push.allow')} icon="open-outline" onPress={() => void Linking.openSettings()} />
          ) : null}
        </Row>
        <Row icon="server-outline" title={t('settings.server')}>
          <TextInput
            value={server}
            onChangeText={setServer}
            autoCapitalize="none"
            autoCorrect={false}
            keyboardType="url"
            accessibilityLabel={t('settings.server')}
            style={[styles.input, { color: p.ink, borderColor: p.lineStrong, backgroundColor: p.raised }]}
          />
          <Button
            label={t('settings.serverSave')}
            icon="save-outline"
            onPress={async () => {
              await setServerUrl(server);
              setServer(normaliseServerUrl(server));
            }}
          />
        </Row>
      </Group>

      <Group title={t('settings.account')}>
        <View style={styles.account}>
          <Avatar name={user?.full_name ?? ''} big />
          <View style={{ flex: 1 }}>
            <Txt size={18} weight="700">
              {user?.full_name}
            </Txt>
            <Txt tone="muted" numberOfLines={1}>
              {user?.email}
            </Txt>
            {user?.badge_number ? (
              <Txt size={size.label} tone="muted">
                {user.badge_number}
              </Txt>
            ) : null}
          </View>
        </View>
        <View style={{ padding: 14 }}>
          <Button label={t('settings.signOut')} icon="log-out-outline" busy={busy} onPress={leave} />
        </View>
      </Group>
    </Screen>
  );
}

const styles = StyleSheet.create({
  input: {
    minHeight: size.touch,
    borderWidth: 1,
    borderRadius: size.radius,
    paddingHorizontal: 12,
    fontSize: size.body,
  },
  account: { flexDirection: 'row', alignItems: 'center', gap: 14, padding: 14 },
});
