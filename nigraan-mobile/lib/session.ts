/**
 * The guard's session on the phone (FR-M11-02, FR-M01-11; F3, scene 5).
 *
 * **Tokens live in the secure store, never in Redux**: a token in the store is
 * a token in any state snapshot that gets logged. The access token lasts
 * fifteen minutes; the refresh token renews it, one renewal at a time however
 * many requests find it expired together, since the server rotates refresh
 * tokens and a second renewal with the same one would be refused as reuse.
 *
 * A refused renewal means the session is over (signed out elsewhere, locked
 * by an administrator, past its twelve hours): the app says so and returns to
 * sign-in rather than retrying a dead token.
 */

import {
  clearTokens,
  forgetUser,
  getRefreshToken,
  getToken,
  saveRefreshToken,
  saveToken,
  saveUser,
} from './secureStore';
import { getServerUrl } from './serverUrl';
import type { TokenPair, User } from '../types';

export class SignInRefused extends Error {
  constructor(
    public readonly status: number,
    public readonly detail: string,
  ) {
    super(detail);
  }
}

export class Unreachable extends Error {}

let renewing: Promise<string | null> | null = null;
let onEnded: (() => void) | null = null;

/** Called once by the app, so a dead session anywhere signs the phone out. */
export function whenSessionEnds(handler: () => void): void {
  onEnded = handler;
}

/**
 * How long sign-in waits for the server. A wrong address does not fail on a
 * phone, it hangs: the request waits for an answer that never comes, and the
 * button spun with no end. After this, the guard is told which address failed.
 *
 * **30 s, not 15.** Checking a password is slow on purpose (bcrypt), and on a
 * busy server a real sign-in took longer than 15 s (measured 15.06 s, cut off,
 * with two consoles, two phones and the pipeline on one laptop; 3.5 s when
 * quieter). A wrong address still answers within half a minute.
 */
const SIGN_IN_TIMEOUT_MS = 30_000;

function withTimeout(init: RequestInit = {}): RequestInit {
  const controller = new AbortController();
  setTimeout(() => controller.abort(), SIGN_IN_TIMEOUT_MS);
  return { ...init, signal: controller.signal };
}

async function post<T>(path: string, body: unknown, token?: string): Promise<T> {
  const base = await getServerUrl();
  let response: Response;
  try {
    response = await fetch(
      `${base}${path}`,
      withTimeout({
        method: 'POST',
        headers: {
          'content-type': 'application/json',
          ...(token ? { authorization: `Bearer ${token}` } : {}),
        },
        body: JSON.stringify(body),
      }),
    );
  } catch {
    throw new Unreachable('server unreachable');
  }
  if (!response.ok) {
    let detail = '';
    try {
      const data = (await response.json()) as { detail?: unknown };
      detail = typeof data.detail === 'string' ? data.detail : '';
    } catch {
      // Not JSON: the status says enough.
    }
    throw new SignInRefused(response.status, detail);
  }
  return response.status === 204 ? (undefined as T) : ((await response.json()) as T);
}

export async function fetchMe(token: string): Promise<User> {
  const base = await getServerUrl();
  let response: Response;
  try {
    response = await fetch(`${base}/auth/me`, withTimeout({ headers: { authorization: `Bearer ${token}` } }));
  } catch {
    throw new Unreachable('server unreachable');
  }
  if (!response.ok) throw new SignInRefused(response.status, '');
  return (await response.json()) as User;
}

/** Email and password to tokens and the person behind them. */
export async function signIn(email: string, password: string): Promise<User> {
  const pair = await post<TokenPair>('/auth/login', { email, password });
  const user = await fetchMe(pair.access_token);
  if (user.role !== 'FIELD_GUARD') {
    // Not this app's user; leave nothing behind.
    await post('/auth/logout', { refresh_token: pair.refresh_token }, pair.access_token).catch(
      () => undefined,
    );
    throw new SignInRefused(403, 'not a field guard');
  }
  await saveToken(pair.access_token);
  await saveRefreshToken(pair.refresh_token);
  await saveUser(user);
  return user;
}

/** A fresh access token, or `null` when the session is over. One renewal at a time. */
export function renew(): Promise<string | null> {
  if (!renewing) {
    renewing = (async () => {
      const refresh = await getRefreshToken();
      if (!refresh) return null;
      try {
        const pair = await post<TokenPair>('/auth/refresh', { refresh_token: refresh });
        await saveToken(pair.access_token);
        await saveRefreshToken(pair.refresh_token);
        return pair.access_token;
      } catch (error) {
        if (error instanceof Unreachable) throw error;
        await clearTokens();
        onEnded?.();
        return null;
      }
    })().finally(() => {
      renewing = null;
    });
  }
  return renewing;
}

export async function accessToken(): Promise<string | null> {
  return getToken();
}

/** Sign out here and on the server; local sign-out holds even offline. */
export async function signOut(): Promise<void> {
  const [token, refresh] = await Promise.all([getToken(), getRefreshToken()]);
  if (token && refresh) {
    await post('/auth/logout', { refresh_token: refresh }, token).catch(() => undefined);
  }
  await clearTokens();
  await forgetUser();
}
