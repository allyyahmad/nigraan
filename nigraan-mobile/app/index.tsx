/**
 * Launch: a guard this phone remembers opens on the lock screen (their
 * fingerprint or password, FR-M11-02); anyone else, on sign-in.
 */

import { Redirect } from 'expo-router';
import React, { useEffect } from 'react';
import { ActivityIndicator, View } from 'react-native';

import { restored } from '../lib/authSlice';
import { getRefreshToken, getUser } from '../lib/secureStore';
import { useAppDispatch, useAppSelector } from '../lib/store';
import { usePalette } from '../lib/theme';

export default function Entry() {
  const dispatch = useAppDispatch();
  const status = useAppSelector((s) => s.auth.status);
  const p = usePalette();

  useEffect(() => {
    if (status !== 'restoring') return;
    Promise.all([getUser(), getRefreshToken()])
      .then(([user, refresh]) => dispatch(restored(user && refresh ? user : null)))
      .catch(() => dispatch(restored(null)));
  }, [status, dispatch]);

  if (status === 'signedIn') return <Redirect href="/(guard)/(tabs)" />;
  if (status === 'signedOut') return <Redirect href="/(auth)/login" />;
  return (
    <View style={{ flex: 1, alignItems: 'center', justifyContent: 'center', backgroundColor: p.canvas }}>
      <ActivityIndicator color={p.ink} />
    </View>
  );
}
