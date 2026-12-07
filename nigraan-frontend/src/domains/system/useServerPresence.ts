import { useEffect, useState } from "react";

/**
 * Whether the estate's server answers, and which system it is, before anyone
 * has signed in.
 *
 * Read from the discovery document (`/.well-known/nigraan.json`), which the
 * server publishes unauthenticated for the guard app to find it on the LAN. It
 * says only what kind of server this is and its site name: no counts, no
 * people, nothing that helps someone who should not be here. An answer that is
 * not Nigraan's (a captive portal, a router's page) counts as unreachable,
 * which is the reason the guard app checks it too.
 *
 * It also says whether a forgotten password can be reset by email here
 * (`password_reset`), so the sign-in page offers the link only when it works.
 */

export type Presence =
  | { state: "checking"; site: null }
  | { state: "reachable"; site: string; emailReset: boolean }
  | { state: "unreachable"; site: null };

const URL = "/.well-known/nigraan.json";
const EVERY_MS = 15_000;
const TIMEOUT_MS = 5_000;

async function ask(): Promise<Presence> {
  const controller = new AbortController();
  const timer = window.setTimeout(() => controller.abort(), TIMEOUT_MS);
  try {
    const response = await fetch(URL, { signal: controller.signal, cache: "no-store" });
    if (!response.ok) return { state: "unreachable", site: null };
    const body = (await response.json()) as { service?: unknown; site?: unknown; password_reset?: unknown };
    if (body.service !== "nigraan" || typeof body.site !== "string")
      return { state: "unreachable", site: null };
    return { state: "reachable", site: body.site, emailReset: body.password_reset === "email" };
  } catch {
    return { state: "unreachable", site: null };
  } finally {
    window.clearTimeout(timer);
  }
}

/** Checked on mount and every fifteen seconds after, so it notices the server going and coming back. */
export function useServerPresence(): Presence {
  const [presence, setPresence] = useState<Presence>({ state: "checking", site: null });
  useEffect(() => {
    let live = true;
    const check = () => void ask().then((next) => live && setPresence(next));
    check();
    const timer = window.setInterval(check, EVERY_MS);
    return () => {
      live = false;
      window.clearInterval(timer);
    };
  }, []);
  return presence;
}
