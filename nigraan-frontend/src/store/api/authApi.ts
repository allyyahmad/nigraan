import { baseApi } from '../baseApi';
import type { LoginRequest, LoginResponse, User } from '../../types';
import { mockAuth } from '../../mocks/auth';

/**
 * M01 Auth endpoints.
 *
 * At the 30% milestone these resolve against the local mock layer (when
 * VITE_USE_MOCKS is true). Post-30%, the same endpoints will hit FastAPI
 * /auth/* with no consumer-side changes.
 */
const useMocks = import.meta.env.VITE_USE_MOCKS !== 'false';

export const authApi = baseApi.injectEndpoints({
  endpoints: (builder) => ({
    login: builder.mutation<LoginResponse, LoginRequest>(
      useMocks
        ? {
            queryFn: async (creds) => {
              const result = await mockAuth.login(creds);
              return result.ok
                ? { data: result.data }
                : { error: { status: 401, data: result.error } };
            },
          }
        : {
            query: (creds) => ({ url: '/auth/login', method: 'POST', body: creds }),
          },
    ),
    me: builder.query<User, void>(
      useMocks
        ? {
            queryFn: async () => {
              const result = await mockAuth.me();
              return result.ok
                ? { data: result.data }
                : { error: { status: 401, data: result.error } };
            },
          }
        : {
            query: () => '/auth/me',
          },
    ),
  }),
});

export const { useLoginMutation, useMeQuery } = authApi;
