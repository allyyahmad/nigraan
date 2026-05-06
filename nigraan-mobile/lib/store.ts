/**
 * Redux store for nigraan-mobile.
 *
 * Includes:
 *  - authSlice: user session, duty status
 *  - incidentSlice: optimistic transitions, cached incidents
 *  - nigraanApi: RTK Query slice (mocked for 30% milestone)
 */

import { configureStore } from '@reduxjs/toolkit';
import { TypedUseSelectorHook, useDispatch, useSelector } from 'react-redux';
import authReducer from './authSlice';
import incidentReducer from './incidentSlice';
import { nigraanApi } from './api';

export const store = configureStore({
  reducer: {
    auth: authReducer,
    incident: incidentReducer,
    [nigraanApi.reducerPath]: nigraanApi.reducer,
  },
  middleware: (getDefaultMiddleware) =>
    getDefaultMiddleware().concat(nigraanApi.middleware),
});

export type RootState = ReturnType<typeof store.getState>;
export type AppDispatch = typeof store.dispatch;

// ─── Typed hooks (use these throughout the app instead of raw hooks) ──────────
export const useAppDispatch: () => AppDispatch = useDispatch;
export const useAppSelector: TypedUseSelectorHook<RootState> = useSelector;
