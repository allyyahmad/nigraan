/**
 * The phone's fingerprint or face, for signing back in (FR-M11-02, FR-M01-11).
 *
 * The biometric never leaves the phone and is not a credential the server
 * sees: it opens the secure store's refresh token, which the server then
 * renews. So a guard whose session has ended (signed out elsewhere, locked by
 * an administrator) is refused at the renewal, fingerprint or not.
 */

import * as LocalAuthentication from 'expo-local-authentication';
import { Platform } from 'react-native';

import { getBiometricOptIn, setBiometricOptIn } from './secureStore';

export async function biometricAvailable(): Promise<boolean> {
  if (Platform.OS === 'web') return false;
  try {
    return (await LocalAuthentication.hasHardwareAsync()) && (await LocalAuthentication.isEnrolledAsync());
  } catch {
    return false;
  }
}

export async function biometricChosen(): Promise<boolean> {
  return (await getBiometricOptIn()) && (await biometricAvailable());
}

export async function chooseBiometric(on: boolean): Promise<void> {
  await setBiometricOptIn(on);
}

export async function confirmWithBiometric(prompt: string, cancel: string): Promise<boolean> {
  try {
    const result = await LocalAuthentication.authenticateAsync({
      promptMessage: prompt,
      cancelLabel: cancel,
      disableDeviceFallback: true,
    });
    return result.success;
  } catch {
    return false;
  }
}
