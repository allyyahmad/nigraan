/**
 * Sign-in (FR-M11-02, FR-M11-10; F3, scene 5).
 *
 * The language comes first, on this screen, before anything is asked. Email
 * and password, then, on a phone with a fingerprint or face unlock, the offer
 * to use it next time. Nothing is prefilled: the old screen arrived with a
 * guard's email and password already typed in.
 */

import { Ionicons } from '@expo/vector-icons';
import { useRouter } from 'expo-router';
import React, { useEffect, useState } from 'react';
import { KeyboardAvoidingView, Platform, Pressable, StyleSheet, Text, TextInput, View } from 'react-native';

import { Button, Card, LanguageSwitch, Screen, Txt } from '../../components/ui';
import { signedIn } from '../../lib/authSlice';
import { biometricAvailable, biometricChosen, chooseBiometric } from '../../lib/biometric';
import { useT } from '../../lib/i18n';
import { getServerUrl, normaliseServerUrl, setServerUrl } from '../../lib/serverUrl';
import { SignInRefused, Unreachable, signIn } from '../../lib/session';
import { useAppDispatch, useAppSelector } from '../../lib/store';
import { size, tint, usePalette } from '../../lib/theme';
import type { User } from '../../types';

export default function SignIn() {
  const { t } = useT();
  const p = usePalette();
  const router = useRouter();
  const dispatch = useAppDispatch();
  const notice = useAppSelector((s) => s.auth.notice);
  const remembered = useAppSelector((s) => s.auth.user?.email ?? '');
  const [email, setEmail] = useState(remembered);
  const [password, setPassword] = useState('');
  const [visible, setVisible] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [offer, setOffer] = useState<User | null>(null);
  // Where sign-in goes, changeable here: before sign-in is the only time a guard
  // on a fresh install can set it, and Settings is behind sign-in.
  const [server, setServer] = useState('');
  const [editingServer, setEditingServer] = useState(false);
  useEffect(() => {
    getServerUrl().then(setServer);
  }, []);

  const finish = (user: User) => {
    dispatch(signedIn(user));
    router.replace('/(guard)/(tabs)');
  };

  const submit = async () => {
    if (!email.trim() || !password) {
      setError(t('signIn.missing'));
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const user = await signIn(email.trim(), password);
      if ((await biometricAvailable()) && !(await biometricChosen())) setOffer(user);
      else finish(user);
    } catch (e) {
      if (e instanceof Unreachable) {
        setError(t('signIn.unreachable', { url: await getServerUrl() }));
        setEditingServer(true);
      } else if (e instanceof SignInRefused) {
        if (e.status === 429) setError(t('signIn.tooMany'));
        else if (/locked/i.test(e.detail)) setError(t('signIn.locked'));
        else if (e.detail === 'not a field guard') setError(t('signIn.notGuard'));
        else if (/password/i.test(e.detail) && e.status === 403) setError(t('signIn.changePassword'));
        else setError(t('signIn.wrong'));
      } else setError(t('signIn.wrong'));
    } finally {
      setBusy(false);
    }
  };

  const field = [styles.input, { color: p.ink, borderColor: p.lineStrong, backgroundColor: p.raised }];

  if (offer) {
    return (
      <Screen>
        <View style={styles.column}>
          <Txt size={size.title} weight="600" role="header">
            {t('biometric.offer')}
          </Txt>
          <Txt tone="muted">{t('biometric.offerBody')}</Txt>
          <Button
            label={t('biometric.yes')}
            variant="primary"
            big
            onPress={async () => {
              await chooseBiometric(true);
              finish(offer);
            }}
          />
          <Button label={t('biometric.no')} onPress={() => finish(offer)} />
        </View>
      </Screen>
    );
  }

  return (
    <KeyboardAvoidingView style={{ flex: 1 }} behavior={Platform.OS === 'ios' ? 'padding' : undefined}>
      <Screen>
        <View style={styles.column}>
          <LanguageSwitch />
          {/* The console's mark: a watching eye in a steel-blue tile. */}
          <View style={styles.brand}>
            <View
              style={[
                styles.mark,
                { backgroundColor: tint(p.action, 0.16), borderColor: tint(p.action, 0.4) },
              ]}
            >
              <Ionicons name="scan-outline" size={34} color={p.action} />
              <View style={[StyleSheet.absoluteFill, styles.centred]}>
                <Ionicons name="eye" size={16} color={p.action} />
              </View>
            </View>
            <Txt size={30} weight="700">
              {t('appName')}
            </Txt>
            <Txt tone="muted">{t('appRole')}</Txt>
          </View>
          {notice === 'ended' ? <Txt role="alert">{t('signIn.ended')}</Txt> : null}
          <Card style={{ gap: 16, padding: 18 }}>
            <View style={{ gap: 8 }}>
              <Txt size={size.label} weight="600">
                {t('signIn.email')}
              </Txt>
              <TextInput
                value={email}
                onChangeText={setEmail}
                autoCapitalize="none"
                autoCorrect={false}
                keyboardType="email-address"
                autoComplete="email"
                textContentType="username"
                accessibilityLabel={t('signIn.email')}
                style={field}
              />
            </View>
            <View style={{ gap: 8 }}>
              <Txt size={size.label} weight="600">
                {t('signIn.password')}
              </Txt>
              <View style={styles.row}>
                <TextInput
                  value={password}
                  onChangeText={setPassword}
                  secureTextEntry={!visible}
                  autoComplete="current-password"
                  textContentType="password"
                  onSubmitEditing={submit}
                  accessibilityLabel={t('signIn.password')}
                  style={[field, { flex: 1 }]}
                />
                <Pressable
                  onPress={() => setVisible((v) => !v)}
                  accessibilityRole="button"
                  style={[styles.show, { borderColor: p.lineStrong }]}
                >
                  <Text style={{ color: p.ink, fontSize: size.label, fontWeight: '600' }}>
                    {visible ? t('signIn.hide') : t('signIn.show')}
                  </Text>
                </Pressable>
              </View>
            </View>
            {error ? (
              <Txt tone="critical" role="alert">
                {error}
              </Txt>
            ) : null}
            <Button
              label={busy ? t('signIn.busy') : t('signIn.submit')}
              variant="primary"
              big
              busy={busy}
              onPress={submit}
              icon="log-in-outline"
            />
          </Card>
          <Card style={{ gap: 10, padding: 14 }}>
            <View style={styles.serverRow}>
              <View style={{ flex: 1 }}>
                <Txt size={size.label} weight="600">
                  {t('signIn.server')}
                </Txt>
                <Txt size={size.label} tone="muted">
                  {server}
                </Txt>
              </View>
              {!editingServer ? (
                <Button
                  label={t('signIn.serverChange')}
                  icon="create-outline"
                  onPress={() => setEditingServer(true)}
                />
              ) : null}
            </View>
            {editingServer ? (
              <>
                <TextInput
                  value={server}
                  onChangeText={setServer}
                  autoCapitalize="none"
                  autoCorrect={false}
                  keyboardType="url"
                  accessibilityLabel={t('signIn.server')}
                  style={field}
                />
                <Txt size={size.label} tone="muted">
                  {t('signIn.serverHint')}
                </Txt>
                <Button
                  label={t('signIn.serverSave')}
                  icon="checkmark-outline"
                  variant="primary"
                  onPress={async () => {
                    await setServerUrl(server);
                    setServer(normaliseServerUrl(server));
                    setEditingServer(false);
                    setError(null);
                  }}
                />
              </>
            ) : null}
          </Card>
        </View>
      </Screen>
    </KeyboardAvoidingView>
  );
}

const styles = StyleSheet.create({
  column: { gap: 18, maxWidth: 480, width: '100%', alignSelf: 'center' },
  brand: { alignItems: 'center', gap: 6, marginTop: 28, marginBottom: 6 },
  centred: { alignItems: 'center', justifyContent: 'center' },
  mark: {
    width: 72,
    height: 72,
    borderRadius: 20,
    borderWidth: 1,
    alignItems: 'center',
    justifyContent: 'center',
    marginBottom: 8,
  },
  row: { flexDirection: 'row', gap: 8 },
  serverRow: { flexDirection: 'row', alignItems: 'center', gap: 12 },
  input: {
    minHeight: size.touch,
    borderWidth: 1,
    borderRadius: size.radius,
    paddingHorizontal: 12,
    fontSize: size.body,
  },
  show: {
    minHeight: size.touch,
    minWidth: 72,
    borderWidth: 1,
    borderRadius: size.radius,
    alignItems: 'center',
    justifyContent: 'center',
    paddingHorizontal: 12,
  },
});
