import { createSlice, type PayloadAction } from "@reduxjs/toolkit";
import type { User } from "../types";

interface AuthState {
  user: User | null;
  accessToken: string | null;
  refreshToken: string | null;
}

const STORAGE_KEY = "nigraan.auth";

/**
 * Browser-only storage. In test/Node environments we no-op so the slice
 * is fully usable in unit tests without touching a real persistence layer.
 */
const safeStorage = (() => {
  if (typeof window === "undefined" || typeof window.localStorage === "undefined") {
    return null;
  }
  try {
    const probeKey = "__nigraan_probe__";
    window.localStorage.setItem(probeKey, "1");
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
  name: "auth",
  initialState: loadInitial(),
  reducers: {
    /**
     * Store the tokens a login returned.
     *
     * **No user**, because `POST /auth/login` does not return one — it returns
     * `TokenPair`. The old signature demanded `{ user, access_token,
     * refresh_token }`, which is the shape the *mock* returned, and it type-checked
     * for months against a response the API has never produced.
     */
    setTokens(state, action: PayloadAction<{ access_token: string; refresh_token: string }>) {
      state.accessToken = action.payload.access_token;
      state.refreshToken = action.payload.refresh_token;
      persist(state);
    },

    /** The identity `/auth/me` reported for the current token. */
    setUser(state, action: PayloadAction<User>) {
      state.user = action.payload;
      persist(state);
    },
    /**
     * A refresh replaced the access token; the session is otherwise unchanged.
     *
     * Separate from `setSession` because the refresh response carries **only**
     * an access token — writing the whole session here would blank the user and
     * the refresh token on every routine renewal.
     */
    tokenRefreshed(state, action: PayloadAction<string>) {
      state.accessToken = action.payload;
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

export const { setTokens, setUser, tokenRefreshed, logout } = authSlice.actions;
export default authSlice.reducer;
