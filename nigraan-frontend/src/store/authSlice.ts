import { createSlice, type PayloadAction } from '@reduxjs/toolkit';
import type { User } from '../types';

interface AuthState {
  user: User | null;
  accessToken: string | null;
  refreshToken: string | null;
}

const STORAGE_KEY = 'nigraan.auth';

/**
 * Browser-only storage. In test/Node environments we no-op so the slice
 * is fully usable in unit tests without touching a real persistence layer.
 */
const safeStorage = (() => {
  if (typeof window === 'undefined' || typeof window.localStorage === 'undefined') {
    return null;
  }
  try {
    const probeKey = '__nigraan_probe__';
    window.localStorage.setItem(probeKey, '1');
    window.localStorage.removeItem(probeKey);
    return window.localStorage;
  } catch {
    return null;
  }
})();

const loadInitial = (): AuthState => {
  if (!safeStorage) return { user: null, accessToken: null, refreshToken: null };
  try {
    const raw = safeStorage.getItem(STORAGE_KEY);
    if (!raw) return { user: null, accessToken: null, refreshToken: null };
    return JSON.parse(raw) as AuthState;
  } catch {
    return { user: null, accessToken: null, refreshToken: null };
  }
};

const persist = (s: AuthState) => {
  if (!safeStorage) return;
  try {
    if (s.accessToken) safeStorage.setItem(STORAGE_KEY, JSON.stringify(s));
    else safeStorage.removeItem(STORAGE_KEY);
  } catch {
    // ignore
  }
};

const authSlice = createSlice({
  name: 'auth',
  initialState: loadInitial(),
  reducers: {
    setSession(
      state,
      action: PayloadAction<{ user: User; access_token: string; refresh_token: string }>,
    ) {
      state.user = action.payload.user;
      state.accessToken = action.payload.access_token;
      state.refreshToken = action.payload.refresh_token;
      persist(state);
    },
    logout(state) {
      state.user = null;
      state.accessToken = null;
      state.refreshToken = null;
      persist(state);
    },
  },
});

export const { setSession, logout } = authSlice.actions;
export default authSlice.reducer;
