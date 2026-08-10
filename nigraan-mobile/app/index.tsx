/**
 * App entry point — restores session from secure store then redirects.
 *
 * If a valid token is found  → navigate to (guard)/index (HomeScreen)
 * If no token               → navigate to (auth)/login
 */

import React, { useEffect } from 'react';
import { View, ActivityIndicator, StyleSheet } from 'react-native';
import { Redirect } from 'expo-router';
import { useAppDispatch, useAppSelector } from '../lib/store';
import { restoreSession, selectToken, selectAuthLoading } from '../lib/authSlice';

export default function EntryPoint() {
  const dispatch = useAppDispatch();
  const token = useAppSelector(selectToken);
  const isLoading = useAppSelector(selectAuthLoading);

  useEffect(() => {
    dispatch(restoreSession());
  }, [dispatch]);

  if (isLoading) {
    return (
      <View style={styles.loader}>
        <ActivityIndicator size="large" color="#DC2626" />
      </View>
    );
  }

  if (token) {
    return <Redirect href="/(guard)" />;
  }

  return <Redirect href="/(auth)/login" />;
}

const styles = StyleSheet.create({
  loader: {
    flex: 1,
    backgroundColor: '#0A0A0F',
    alignItems: 'center',
    justifyContent: 'center',
  },
});
