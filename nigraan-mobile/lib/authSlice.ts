/**
 * Who is signed in, and whether the screen is locked (FR-M11-02, FR-M01-11).
 *
 * The lock is a screen, not a sign-out: while it is up the socket stays
 * connected and a new assignment still sounds, so a locked phone in a pocket
 * still reaches its guard. Opening it takes the phone's biometric or the
 * password.
 */

import { createSlice, type PayloadAction } from '@reduxjs/toolkit';

import type { User } from '../types';

type Status = 'restoring' | 'signedOut' | 'signedIn';

interface AuthState {
  status: Status;
  user: User | null;
  locked: boolean;
  /** Why the screen is locked: idle for five minutes, or a remembered guard
   *  opening the app. The lock screen says which, so neither reads as the other. */
  lockedBy: 'idle' | 'launch' | null;
  /** Why the last session ended, shown once on the sign-in screen. */
  notice: 'ended' | null;
}

const initialState: AuthState = {
  status: 'restoring',
  user: null,
  locked: false,
  lockedBy: null,
  notice: null,
};

const authSlice = createSlice({
  name: 'auth',
  initialState,
  reducers: {
    /** At launch: a remembered guard opens on the lock; nobody remembered, on sign-in. */
    restored(state, action: PayloadAction<User | null>) {
      state.user = action.payload;
      state.status = action.payload ? 'signedIn' : 'signedOut';
      state.locked = action.payload !== null;
      state.lockedBy = action.payload !== null ? 'launch' : null;
    },
    signedIn(state, action: PayloadAction<User>) {
      state.user = action.payload;
      state.status = 'signedIn';
      state.locked = false;
      state.notice = null;
    },
    locked(state) {
      if (state.status === 'signedIn') {
        state.locked = true;
        state.lockedBy = 'idle';
      }
    },
    unlocked(state) {
      state.locked = false;
    },
    signedOut(state, action: PayloadAction<'ended' | undefined>) {
      state.status = 'signedOut';
      state.locked = false;
      state.notice = action.payload ?? null;
      if (!action.payload) state.user = null;
    },
  },
});

export const { restored, signedIn, locked, unlocked, signedOut } = authSlice.actions;
export default authSlice.reducer;
