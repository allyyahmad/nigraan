/**
 * Auth slice — manages logged-in user, tokens, and duty status for M11.
 *
 * Tokens are persisted to expo-secure-store by the async thunks; the slice
 * itself only holds the runtime state.
 */

import { createSlice, createAsyncThunk, PayloadAction } from '@reduxjs/toolkit';
import type { User, DutyStatus } from '../types';
import {
  saveToken,
  saveRefreshToken,
  getToken,
  getUser,
  clearTokens,
} from './secureStore';

// ---------------------------------------------------------------------------
// State
// ---------------------------------------------------------------------------
interface AuthState {
  user: User | null;
  accessToken: string | null;
  dutyStatus: DutyStatus;
  isLoading: boolean;
  error: string | null;
  biometricOptIn: boolean;
}

const initialState: AuthState = {
  user: null,
  accessToken: null,
  dutyStatus: 'OFF_DUTY',
  isLoading: false,
  error: null,
  biometricOptIn: false,
};

// ---------------------------------------------------------------------------
// Thunks
// ---------------------------------------------------------------------------

/**
 * Restore session from secure store on app launch.
 * Returns the token if present so the root layout can decide to skip login.
 */
export const restoreSession = createAsyncThunk(
  'auth/restoreSession',
  async () => {
    const [token, user] = await Promise.all([getToken(), getUser()]);
    return { token, user };
  },
);

/**
 * Persist tokens after a successful login.
 */
export const persistTokens = createAsyncThunk(
  'auth/persistTokens',
  async ({
    accessToken,
    refreshToken,
  }: {
    accessToken: string;
    refreshToken: string;
  }) => {
    await saveToken(accessToken);
    await saveRefreshToken(refreshToken);
    return accessToken;
  },
);

/**
 * Clear tokens on logout.
 */
export const logoutAndClear = createAsyncThunk(
  'auth/logoutAndClear',
  async () => {
    await clearTokens();
  },
);

// ---------------------------------------------------------------------------
// Slice
// ---------------------------------------------------------------------------
const authSlice = createSlice({
  name: 'auth',
  initialState,
  reducers: {
    setUser(state, action: PayloadAction<User>) {
      state.user = action.payload;
    },
    setAccessToken(state, action: PayloadAction<string>) {
      state.accessToken = action.payload;
    },
    setDutyStatus(state, action: PayloadAction<DutyStatus>) {
      state.dutyStatus = action.payload;
    },
    setBiometricOptIn(state, action: PayloadAction<boolean>) {
      state.biometricOptIn = action.payload;
    },
    clearAuth(state) {
      state.user = null;
      state.accessToken = null;
      state.dutyStatus = 'OFF_DUTY';
      state.error = null;
    },
  },
  extraReducers: (builder) => {
    builder
      // restoreSession
      .addCase(restoreSession.pending, (state) => {
        state.isLoading = true;
      })
      .addCase(restoreSession.fulfilled, (state, action) => {
        state.isLoading = false;
        if (action.payload.token) {
          state.accessToken = action.payload.token;
          state.user = action.payload.user;
        }
      })
      .addCase(restoreSession.rejected, (state) => {
        state.isLoading = false;
      })
      // persistTokens
      .addCase(persistTokens.fulfilled, (state, action) => {
        state.accessToken = action.payload;
      })
      // logoutAndClear
      .addCase(logoutAndClear.fulfilled, (state) => {
        state.user = null;
        state.accessToken = null;
        state.dutyStatus = 'OFF_DUTY';
        state.error = null;
      });
  },
});

export const {
  setUser,
  setAccessToken,
  setDutyStatus,
  setBiometricOptIn,
  clearAuth,
} = authSlice.actions;

export default authSlice.reducer;

// ---------------------------------------------------------------------------
// Selectors
// ---------------------------------------------------------------------------
export const selectUser = (state: { auth: AuthState }) => state.auth.user;
export const selectToken = (state: { auth: AuthState }) =>
  state.auth.accessToken;
export const selectDutyStatus = (state: { auth: AuthState }) =>
  state.auth.dutyStatus;
export const selectBiometricOptIn = (state: { auth: AuthState }) =>
  state.auth.biometricOptIn;
export const selectAuthLoading = (state: { auth: AuthState }) =>
  state.auth.isLoading;
