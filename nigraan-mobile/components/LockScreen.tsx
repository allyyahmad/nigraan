/**
 * The lock (FR-M01-11, FR-M11-02): after five idle minutes, and at every
 * launch for a remembered guard. The fingerprint opens it when the guard chose
 * that; the password always does. Behind it the session is live, so a new
 * assignment is announced here too.
 */

import React, { useEffect, useState } from 'react';
import { StyleSheet, TextInput, View } from 'react-native';

import { biometricChosen, confirmWithBiometric } from '../lib/biometric';
import { signedIn, signedOut, unlocked } from '../lib/authSlice';
import { useT } from '../lib/i18n';
import { useArrival } from '../lib/realtime';
import { SignInRefused, Unreachable, renew, signIn, signOut } from '../lib/session';
import { useAppDispatch, useAppSelector } from '../lib/store';
import { priorityColour, size, usePalette } from '../lib/theme';
import { Avatar, Button, Card, Heading, IconTile, Txt } from './ui';

export function LockScreen() {
  const { t, tx, rtl } = useT();
  const p = usePalette();
  const dispatch = useAppDispatch();
  const user = useAppSelector((s) => s.auth.user);
  const lockedBy = useAppSelector((s) => s.auth.lockedBy);
  const arrival = useArrival();
  const [bio, setBio] = useState(false);
  const [password, setPassword] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const viaBiometric = async () => {
    setError(null);
    if (!(await confirmWithBiometric(t('biometric.prompt'), t('common.cancel')))) {
      setError(t('biometric.failed'));
      return;
    }
    setBusy(true);
    try {
      // The fingerprint opened the phone's token; the server decides whether
      // the session behind it is still alive.
      if (await renew()) dispatch(unlocked());
    } catch {
      setError(t('signIn.unreachable'));
    } finally {
      setBusy(false);
    }
  };

  useEffect(() => {
    biometricChosen().then((chosen) => {
      setBio(chosen);
      if (chosen) viaBiometric();
    });
    // Once, as the lock appears.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const viaPassword = async () => {
    if (!user || !password) return;
    setBusy(true);
    setError(null);
    try {
      dispatch(signedIn(await signIn(user.email, password)));
    } catch (e) {
      if (e instanceof Unreachable) setError(t('signIn.unreachable'));
      else if (e instanceof SignInRefused && e.status === 401) setError(t('signIn.wrong'));
      else if (e instanceof SignInRefused && /locked/i.test(e.detail)) setError(t('signIn.locked'));
      else setError(t('signIn.wrong'));
    } finally {
      setBusy(false);
    }
  };

  return (
    <View
      style={[StyleSheet.absoluteFill, styles.frame, { backgroundColor: p.canvas }]}
      accessibilityViewIsModal
      testID="lock-screen"
    >
      <View style={styles.body}>
        <IconTile name="lock-closed" />
        <Heading>{t('lock.title')}</Heading>
        <Txt tone="muted">{t(lockedBy === 'idle' ? 'lock.body' : 'lock.launch')}</Txt>
        {user ? (
          <View style={styles.who}>
            <Avatar name={user.full_name} />
            {/* A Latin name in an Urdu screen still sits on the Urdu side. */}
            <Txt size={20} weight="700" style={{ flex: 1, textAlign: rtl ? 'right' : 'left' }}>
              {user.full_name}
            </Txt>
          </View>
        ) : null}
        {arrival ? (
          <Card accent={priorityColour(p, arrival.priority)}>
            <Txt weight="600" role="alert">
              {t('assigned.title')}: {tx(`class.${arrival.crime_class}`, arrival.crime_class)}
            </Txt>
          </Card>
        ) : null}
        {bio ? (
          <Button label={t('biometric.unlock')} variant="primary" big onPress={viaBiometric} busy={busy} />
        ) : null}
        <View style={{ gap: 8 }}>
          <Txt size={size.label} weight="600">
            {t('signIn.password')}
          </Txt>
          <TextInput
            value={password}
            onChangeText={setPassword}
            secureTextEntry
            onSubmitEditing={viaPassword}
            accessibilityLabel={t('signIn.password')}
            style={[styles.input, { color: p.ink, borderColor: p.lineStrong, backgroundColor: p.raised }]}
          />
          <Button
            label={bio ? t('lock.password') : t('signIn.submit')}
            variant={bio ? 'secondary' : 'primary'}
            onPress={viaPassword}
            busy={busy && !bio}
            disabled={!password}
          />
        </View>
        {error ? (
          <Txt tone="critical" role="alert">
            {error}
          </Txt>
        ) : null}
        <Button
          label={t('settings.signOut')}
          variant="quiet"
          onPress={async () => {
            await signOut();
            dispatch(signedOut());
          }}
        />
      </View>
    </View>
  );
}

const styles = StyleSheet.create({
  frame: { zIndex: 20, justifyContent: 'center' },
  who: { flexDirection: 'row', alignItems: 'center', gap: 12 },
  body: { padding: size.gutter, gap: 16, maxWidth: 480, width: '100%', alignSelf: 'center' },
  input: {
    minHeight: size.touch,
    borderWidth: 1,
    borderRadius: size.radius,
    paddingHorizontal: 12,
    fontSize: size.body,
  },
});
