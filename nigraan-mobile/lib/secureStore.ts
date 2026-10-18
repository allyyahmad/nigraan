/**
 * Thin wrapper around expo-secure-store.
 *
 * Keys are namespaced under "nigraan." to avoid collision if the device
 * runs other apps backed by the same keychain.
 */

import * as SecureStore from 'expo-secure-store';
import { Platform } from 'react-native';
import type { User } from '../types';

const PREFIX = 'nigraan.';

export const TOKEN_KEY = `${PREFIX}access_token`;
export const REFRESH_TOKEN_KEY = `${PREFIX}refresh_token`;
export const BIOMETRIC_OPT_IN_KEY = `${PREFIX}biometric_opt_in`;
export const USER_KEY = `${PREFIX}user`;

function webStorage() {
  if (typeof localStorage === 'undefined') return null;
  return localStorage;
}

export async function setItem(key: string, value: string): Promise<void> {
  if (Platform.OS === 'web') {
    webStorage()?.setItem(key, value);
    return;
  }
  await SecureStore.setItemAsync(key, value);
}

export async function getItem(key: string): Promise<string | null> {
  if (Platform.OS === 'web') {
    return webStorage()?.getItem(key) ?? null;
  }
  return SecureStore.getItemAsync(key);
}

async function deleteItem(key: string): Promise<void> {
  if (Platform.OS === 'web') {
    webStorage()?.removeItem(key);
    return;
  }
  await SecureStore.deleteItemAsync(key);
}

export async function saveToken(token: string): Promise<void> {
  await setItem(TOKEN_KEY, token);
}

export async function getToken(): Promise<string | null> {
  return getItem(TOKEN_KEY);
}

export async function saveRefreshToken(token: string): Promise<void> {
  await setItem(REFRESH_TOKEN_KEY, token);
}

export async function getRefreshToken(): Promise<string | null> {
  return getItem(REFRESH_TOKEN_KEY);
}

/** The user record stays, so the lock screen can greet them and re-sign in by password. */
export async function clearTokens(): Promise<void> {
  await Promise.all([deleteItem(TOKEN_KEY), deleteItem(REFRESH_TOKEN_KEY)]);
}

export async function forgetUser(): Promise<void> {
  await deleteItem(USER_KEY);
}

export async function saveUser(user: User): Promise<void> {
  await setItem(USER_KEY, JSON.stringify(user));
}

export async function getUser(): Promise<User | null> {
  const raw = await getItem(USER_KEY);
  if (!raw) return null;
  try {
    return JSON.parse(raw) as User;
  } catch {
    return null;
  }
}

export async function setBiometricOptIn(value: boolean): Promise<void> {
  await setItem(BIOMETRIC_OPT_IN_KEY, value ? '1' : '0');
}

export async function getBiometricOptIn(): Promise<boolean> {
  const val = await getItem(BIOMETRIC_OPT_IN_KEY);
  return val === '1';
}
