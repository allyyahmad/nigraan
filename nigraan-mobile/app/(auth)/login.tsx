/**
 * LoginScreen — email + password form for FIELD_GUARD authentication.
 *
 * Features:
 *  - Email + password inputs
 *  - "Enable biometric on next sign-in" hint checkbox (persisted via secure store)
 *  - Error display on invalid credentials
 *  - Navigates to HomeScreen on success
 */

import React, { useState } from 'react';
import {
  View,
  Text,
  TextInput,
  Pressable,
  StyleSheet,
  ScrollView,
  KeyboardAvoidingView,
  Platform,
  ActivityIndicator,
  Switch,
} from 'react-native';
import { useRouter } from 'expo-router';
import { useAppDispatch } from '../../lib/store';
import { useLoginMutation } from '../../lib/api';
import {
  setAccessToken,
  setUser,
  setBiometricOptIn,
  persistTokens,
} from '../../lib/authSlice';
import {
  saveUser,
  setBiometricOptIn as storeSetBiometricOptIn,
} from '../../lib/secureStore';

export default function LoginScreen() {
  const router = useRouter();
  const dispatch = useAppDispatch();
  const [login, { isLoading }] = useLoginMutation();

  const [email, setEmail] = useState('guard@nigraan.io');
  const [password, setPassword] = useState('guard123');
  const [biometricHint, setBiometricHint] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [passwordVisible, setPasswordVisible] = useState(false);

  async function handleLogin() {
    setErrorMsg(null);
    if (!email.trim() || !password.trim()) {
      setErrorMsg('Email and password are required.');
      return;
    }
    try {
      const result = await login({ email: email.trim(), password }).unwrap();
      dispatch(setAccessToken(result.access_token));
      dispatch(setUser(result.user));
      dispatch(setBiometricOptIn(biometricHint));

      try {
        await dispatch(
          persistTokens({
            accessToken: result.access_token,
            refreshToken: result.refresh_token,
          }),
        ).unwrap();
        await saveUser(result.user);
        await storeSetBiometricOptIn(biometricHint);
      } catch {
        // Keep the demo usable even when secure storage is unavailable.
      }

      router.replace('/');
    } catch (err: unknown) {
      const apiError = err as { data?: { detail?: string } };
      setErrorMsg(
        apiError?.data?.detail ?? 'Login failed. Check your credentials.',
      );
    }
  }

  return (
    <KeyboardAvoidingView
      style={styles.flex}
      behavior={Platform.OS === 'ios' ? 'padding' : 'height'}
    >
      <ScrollView
        contentContainerStyle={styles.container}
        keyboardShouldPersistTaps="handled"
      >
        {/* Branding */}
        <View style={styles.brandRow}>
          <View style={styles.brandDot} />
          <Text style={styles.brandName}>NIGRAAN</Text>
        </View>
        <Text style={styles.tagline}>Field Guard Portal</Text>

        {/* Form card */}
        <View style={styles.card}>
          <Text style={styles.cardTitle}>Sign In</Text>

          {/* Email */}
          <Text style={styles.fieldLabel}>EMAIL</Text>
          <TextInput
            style={styles.input}
            value={email}
            onChangeText={setEmail}
            placeholder="guard@nigraan.io"
            placeholderTextColor="#4B5563"
            keyboardType="email-address"
            autoCapitalize="none"
            autoCorrect={false}
            returnKeyType="next"
            accessibilityLabel="Email address"
          />

          {/* Password */}
          <Text style={styles.fieldLabel}>PASSWORD</Text>
          <View style={styles.passwordRow}>
            <TextInput
              style={[styles.input, styles.passwordInput]}
              value={password}
              onChangeText={setPassword}
              placeholder="••••••••"
              placeholderTextColor="#4B5563"
              secureTextEntry={!passwordVisible}
              returnKeyType="done"
              onSubmitEditing={handleLogin}
              accessibilityLabel="Password"
            />
            <Pressable
              style={styles.eyeBtn}
              onPress={() => setPasswordVisible((v) => !v)}
              accessibilityLabel={passwordVisible ? 'Hide password' : 'Show password'}
            >
              <Text style={styles.eyeIcon}>{passwordVisible ? '🙈' : '👁️'}</Text>
            </Pressable>
          </View>

          {/* Error */}
          {errorMsg && (
            <View style={styles.errorBox}>
              <Text style={styles.errorText}>{errorMsg}</Text>
            </View>
          )}

          {/* Biometric opt-in hint */}
          <View style={styles.biometricRow}>
            <Text style={styles.biometricLabel}>
              Enable biometric on next sign-in
            </Text>
            <Switch
              value={biometricHint}
              onValueChange={setBiometricHint}
              thumbColor={biometricHint ? '#DC2626' : '#6B7280'}
              trackColor={{ false: '#374151', true: '#7F1D1D' }}
              accessibilityLabel="Enable biometric authentication on next sign-in"
            />
          </View>

          {/* Submit */}
          <Pressable
            style={({ pressed }) => [
              styles.loginBtn,
              pressed && styles.loginBtnPressed,
              isLoading && styles.loginBtnDisabled,
            ]}
            onPress={handleLogin}
            disabled={isLoading}
            accessibilityRole="button"
            accessibilityLabel="Sign in"
          >
            {isLoading ? (
              <ActivityIndicator color="#FFFFFF" />
            ) : (
              <Text style={styles.loginBtnText}>SIGN IN</Text>
            )}
          </Pressable>
        </View>

        {/* Demo hint */}
        <Text style={styles.demoHint}>
          Demo: guard@nigraan.io / guard123
        </Text>
        <Text style={styles.demoHintMuted}>
          Also accepts guard@nigraan.local / demo
        </Text>
      </ScrollView>
    </KeyboardAvoidingView>
  );
}

const styles = StyleSheet.create({
  flex: {
    flex: 1,
    backgroundColor: '#0A0A0F',
  },
  container: {
    flexGrow: 1,
    justifyContent: 'center',
    padding: 24,
  },
  brandRow: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 10,
    marginBottom: 4,
  },
  brandDot: {
    width: 14,
    height: 14,
    borderRadius: 7,
    backgroundColor: '#DC2626',
  },
  brandName: {
    color: '#F9FAFB',
    fontSize: 28,
    fontWeight: '900',
    letterSpacing: 6,
  },
  tagline: {
    color: '#6B7280',
    fontSize: 14,
    letterSpacing: 1.5,
    marginBottom: 36,
  },
  card: {
    backgroundColor: '#111827',
    borderRadius: 12,
    padding: 24,
    borderWidth: 1,
    borderColor: '#1F2937',
  },
  cardTitle: {
    color: '#F9FAFB',
    fontSize: 20,
    fontWeight: '700',
    marginBottom: 24,
  },
  fieldLabel: {
    color: '#9CA3AF',
    fontSize: 11,
    fontWeight: '700',
    letterSpacing: 1.2,
    marginBottom: 6,
  },
  input: {
    backgroundColor: '#1F2937',
    borderWidth: 1,
    borderColor: '#374151',
    borderRadius: 8,
    color: '#F9FAFB',
    fontSize: 16,
    paddingHorizontal: 14,
    paddingVertical: 13,
    marginBottom: 18,
  },
  passwordRow: {
    position: 'relative',
    marginBottom: 18,
  },
  passwordInput: {
    marginBottom: 0,
    paddingRight: 50,
  },
  eyeBtn: {
    position: 'absolute',
    right: 12,
    justifyContent: 'center',
    alignItems: 'center',
    width: 44,
    height: 44,
    top: '50%',
    transform: [{ translateY: -22 }],
  },
  eyeIcon: {
    fontSize: 18,
  },
  errorBox: {
    backgroundColor: '#7F1D1D',
    borderRadius: 6,
    padding: 12,
    marginBottom: 18,
    borderLeftWidth: 3,
    borderLeftColor: '#DC2626',
  },
  errorText: {
    color: '#FCA5A5',
    fontSize: 14,
  },
  biometricRow: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    marginBottom: 24,
  },
  biometricLabel: {
    color: '#9CA3AF',
    fontSize: 14,
    flex: 1,
    marginRight: 12,
  },
  loginBtn: {
    backgroundColor: '#DC2626',
    borderRadius: 8,
    height: 52,
    alignItems: 'center',
    justifyContent: 'center',
  },
  loginBtnPressed: {
    opacity: 0.8,
    transform: [{ scale: 0.98 }],
  },
  loginBtnDisabled: {
    opacity: 0.5,
  },
  loginBtnText: {
    color: '#FFFFFF',
    fontSize: 16,
    fontWeight: '700',
    letterSpacing: 2,
  },
  demoHint: {
    color: '#4B5563',
    fontSize: 12,
    textAlign: 'center',
    marginTop: 24,
  },
  demoHintMuted: {
    color: '#374151',
    fontSize: 11,
    textAlign: 'center',
    marginTop: 6,
  },
});
