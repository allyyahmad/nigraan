/**
 * Where the edge server is — BDR-009, FR-M06-09a, task 4.9 (was 2.7b).
 *
 * **The address is not a constant, and that is the whole point of BDR-009.**
 * The guard app talks to a box on the society's LAN, not to a cloud endpoint:
 * during an internet partition that box is still reachable and FCM is not, and
 * dispatch has to keep working. A hard-coded public hostname would make the one
 * channel that survives an outage depend on the outage being over.
 *
 * Resolution order, first hit wins:
 *
 * 1. **A value the guard configured**, stored on the device. An installer who
 *    knows the address should be able to type it once.
 * 2. **`EXPO_PUBLIC_API_URL`** from the build, for development and for a fleet
 *    deployed with a known address.
 * 3. **mDNS discovery** — `_nigraan._tcp.local`, which the server advertises
 *    when `MDNS_ENABLED` is on. *Not yet implemented here*: the server half
 *    exists (`app/realtime/discovery.py`) and is off by default because a
 *    container on Docker's bridge advertises an address no phone can route to.
 *    Turning it on needs host networking and a real handset on a real LAN, and
 *    a discovery that silently resolves to an unreachable address is worse than
 *    none — the client stops looking.
 *
 * Until (3) lands, a deployment sets (1) or (2), and this module says which was
 * used rather than failing silently.
 */

import * as SecureStore from 'expo-secure-store';

const CONFIGURED_KEY = 'nigraan.server_url';

/** The build-time default. `EXPO_PUBLIC_` names are inlined by Expo at bundle
 *  time, so this is a literal in the shipped bundle rather than a runtime read
 *  — which is why it is typed off a narrowed global instead of `@types/node`,
 *  a package a React Native app has no other use for. */
const FROM_BUILD: string =
  (globalThis as { process?: { env?: Record<string, string | undefined> } }).process?.env
    ?.EXPO_PUBLIC_API_URL ?? '';

/** Where the app looks while nothing else is configured. */
export const FALLBACK_URL = 'http://10.0.2.2:8000/api/v1';

let cached: string | null = null;

export async function getServerUrl(): Promise<string> {
  if (cached) return cached;
  try {
    const stored = await SecureStore.getItemAsync(CONFIGURED_KEY);
    if (stored) {
      cached = stored;
      return stored;
    }
  } catch {
    // A device with no secure store is a development simulator. Fall through.
  }
  const resolved = FROM_BUILD || FALLBACK_URL;
  cached = resolved;
  return resolved;
}

export async function setServerUrl(url: string): Promise<void> {
  cached = url;
  await SecureStore.setItemAsync(CONFIGURED_KEY, url);
}

/** For a settings screen: which of the three answered. */
export async function serverUrlSource(): Promise<'configured' | 'build' | 'fallback'> {
  try {
    if (await SecureStore.getItemAsync(CONFIGURED_KEY)) return 'configured';
  } catch {
    /* fall through */
  }
  return FROM_BUILD ? 'build' : 'fallback';
}
