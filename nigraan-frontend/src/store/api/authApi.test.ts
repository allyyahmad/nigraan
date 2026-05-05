// @vitest-environment jsdom
import { describe, it, expect } from 'vitest';
import { configureStore } from '@reduxjs/toolkit';
import { setupListeners } from '@reduxjs/toolkit/query';

import authReducer, { logout } from '../authSlice';
import uiReducer from '../uiSlice';
import { baseApi } from '../baseApi';
import { authApi } from './authApi';

/**
 * Verifies the mock auth round-trip: login mutation returns a session
 * for a valid demo account and rejects an invalid one. This locks the
 * Phase-1 mock contract so the same RTK Query consumer code works
 * unchanged when milestone-2 swaps the base URL to FastAPI.
 */
describe('authApi (mock-backed)', () => {
  const makeStore = () => {
    const s = configureStore({
      reducer: {
        auth: authReducer,
        ui: uiReducer,
        [baseApi.reducerPath]: baseApi.reducer,
      },
      middleware: (gd) => gd().concat(baseApi.middleware),
    });
    setupListeners(s.dispatch);
    return s;
  };

  it('logs in a known operator account and returns canonical role', async () => {
    const store = makeStore();
    const result = await store.dispatch(
      authApi.endpoints.login.initiate({
        email: 'operator@nigraan.local',
        password: 'demo',
      }),
    );
    expect('data' in result).toBe(true);
    if ('data' in result) {
      expect(result.data!.user.role).toBe('OPERATOR');
      expect(result.data!.user.email).toBe('operator@nigraan.local');
      expect(result.data!.access_token).toMatch(/^mock\./);
    }
  });

  it('rejects unknown credentials with a 401-shaped error', async () => {
    const store = makeStore();
    const result = await store.dispatch(
      authApi.endpoints.login.initiate({
        email: 'wrong@example.com',
        password: 'whatever',
      }),
    );
    expect('error' in result).toBe(true);
  });

  it('logout action clears the persisted session', () => {
    const store = makeStore();
    store.dispatch({
      type: 'auth/setSession',
      payload: {
        user: {
          user_id: 'u1',
          email: 'x@x',
          role: 'OPERATOR',
          full_name: 'X',
          is_active: true,
        },
        access_token: 'tok',
        refresh_token: 'r',
      },
    });
    expect(store.getState().auth.user).not.toBeNull();
    store.dispatch(logout());
    expect(store.getState().auth.user).toBeNull();
    expect(store.getState().auth.accessToken).toBeNull();
  });
});
