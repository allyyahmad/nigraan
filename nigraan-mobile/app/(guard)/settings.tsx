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
import { Linking, Switch, TextInput, View } from 'react-native';

import { Button, Card, Label, LanguageSwitch, Screen, Txt } from '../../components/ui';
import { usePushTokenMutation, useSetDutyMutation } from '../../lib/api';
import { signedOut } from '../../lib/authSlice';
import { clearOutbox } from '../../lib/outbox';
import { biometricAvailable, biometricChosen, chooseBiometric } from '../../lib/biometric';
import { useT } from '../../lib/i18n';
import { usePushState } from '../../lib/push';
import { getServerUrl, setServerUrl } from '../../lib/serverUrl';
import { signOut } from '../../lib/session';
import { useAppDispatch, useAppSelector } from '../../lib/store';
import { size, usePalette } from '../../lib/theme';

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
    <Screen>
      <Txt size={size.title} weight="600" role="header">
        {t('settings.title')}
      </Txt>

      <Card>
        <Label>{t('settings.language')}</Label>
        <LanguageSwitch />
      </Card>

      <Card>
        <Label>{t('settings.biometric')}</Label>
        {hasBio ? (
          <View
            style={{ flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', gap: 12 }}
          >
            <Txt style={{ flex: 1 }}>{t('settings.biometric')}</Txt>
            <Switch
              value={bio}
              onValueChange={async (on) => {
                setBio(on);
                await chooseBiometric(on);
              }}
              accessibilityLabel={t('settings.biometric')}
            />
          </View>
        ) : (
          <Txt tone="muted">{t('settings.biometricNone')}</Txt>
        )}
      </Card>

      <Card>
        <Label>{t('settings.push')}</Label>
        <Txt tone={push === 'on' ? undefined : 'muted'}>{t(`push.${push}`)}</Txt>
        {push === 'denied' && <Button label={t('push.allow')} onPress={() => void Linking.openSettings()} />}
      </Card>

      <Card>
        <Label>{t('settings.server')}</Label>
        <TextInput
          value={server}
          onChangeText={setServer}
          autoCapitalize="none"
          autoCorrect={false}
          keyboardType="url"
          accessibilityLabel={t('settings.server')}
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
        <Button label={t('settings.serverSave')} onPress={() => setServerUrl(server.trim())} />
      </Card>

      <Card>
        <Label>{t('settings.signedInAs')}</Label>
        <Txt weight="600">{user?.full_name}</Txt>
        <Txt tone="muted">{user?.email}</Txt>
        <Button label={t('settings.signOut')} busy={busy} onPress={leave} />
      </Card>
    </Screen>
  );
}
