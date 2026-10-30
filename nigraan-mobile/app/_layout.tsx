/**
 * The app's frame (F3, scene 5): the store, the language and its direction,
 * the five-minute lock, the socket while signed in, and push.
 *
 * The lock and a new assignment are drawn over whatever screen is showing,
 * so neither depends on where the guard happened to be.
 */

import { Stack } from 'expo-router';
import { StatusBar } from 'expo-status-bar';
import React, { useEffect } from 'react';
import { AppState, Platform, View } from 'react-native';
import { GestureHandlerRootView } from 'react-native-gesture-handler';
import { Provider } from 'react-redux';

import { ArrivalAlert } from '../components/ArrivalAlert';
import { LockScreen } from '../components/LockScreen';
import { HelpAlert } from '../components/Notices';
import { nigraanApi } from '../lib/api';
import { signedOut } from '../lib/authSlice';
import { I18nProvider, useT } from '../lib/i18n';
import { useIdleLock } from '../lib/idleLock';
import { flush, loadOutbox } from '../lib/outbox';
import { usePush } from '../lib/push';
import { connect, disconnect } from '../lib/realtime';
import { whenSessionEnds } from '../lib/session';
import { store, useAppDispatch, useAppSelector } from '../lib/store';
import { usePalette } from '../lib/theme';

function Frame() {
  const { rtl } = useT();
  const p = usePalette();
  const dispatch = useAppDispatch();
  const status = useAppSelector((s) => s.auth.status);
  const isLocked = useAppSelector((s) => s.auth.locked);
  const touch = useIdleLock();
  const signedIn = status === 'signedIn';

  useEffect(() => {
    whenSessionEnds(() => dispatch(signedOut('ended')));
  }, [dispatch]);

  useEffect(() => {
    if (signedIn) connect(dispatch);
    else disconnect();
  }, [signedIn, dispatch]);

  usePush(signedIn);

  // The guard's actions kept from last time, sent as soon as they can be; a
  // sent one refreshes what it changed.
  useEffect(() => {
    if (!signedIn) return;
    void loadOutbox(() =>
      dispatch(
        nigraanApi.util.invalidateTags([
          { type: 'Assignment', id: 'LIST' },
          { type: 'Duty', id: 'ME' },
        ]),
      ),
    );
    const sub = AppState.addEventListener('change', (state) => {
      if (state === 'active') void flush();
    });
    return () => sub.remove();
  }, [signedIn, dispatch]);

  // The phone's layout engine flips rows by the `direction` style below; the
  // browser build (react-native-web) ignores that style and reads the
  // document's own direction instead.
  useEffect(() => {
    if (Platform.OS === 'web') document.documentElement.dir = rtl ? 'rtl' : 'ltr';
  }, [rtl]);

  return (
    <View
      style={{ flex: 1, direction: rtl ? 'rtl' : 'ltr', backgroundColor: p.canvas }}
      onStartShouldSetResponderCapture={() => {
        touch();
        return false;
      }}
    >
      <StatusBar style="auto" />
      <Stack screenOptions={{ headerShown: false, contentStyle: { backgroundColor: p.canvas } }} />
      {signedIn && !isLocked ? <ArrivalAlert /> : null}
      {signedIn && !isLocked ? <HelpAlert /> : null}
      {signedIn && isLocked ? <LockScreen /> : null}
    </View>
  );
}

export default function RootLayout() {
  return (
    <GestureHandlerRootView style={{ flex: 1 }}>
      <Provider store={store}>
        <I18nProvider>
          <Frame />
        </I18nProvider>
      </Provider>
    </GestureHandlerRootView>
  );
}
