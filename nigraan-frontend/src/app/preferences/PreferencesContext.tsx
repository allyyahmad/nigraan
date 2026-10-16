import { useEffect, useState, type ReactNode } from "react";

import { DEFAULTS, PREFS_KEY, PrefCtx, type Prefs, type PrefsContext } from "./preferences";

/**
 * Operator preferences, persisted to `localStorage`.
 *
 * **This file exports the provider and nothing else.** The context, its types
 * and the `usePreferences` hook live beside it, because a module exporting both
 * a component and a non-component breaks Fast Refresh — see `preferences.ts`.
 */
export const PreferencesProvider = ({ children }: { children: ReactNode }) => {
  const [prefs, setPrefs] = useState<Prefs>(() => {
    try {
      const raw = localStorage.getItem(PREFS_KEY);
      return raw ? { ...DEFAULTS, ...JSON.parse(raw) } : DEFAULTS;
    } catch {
      return DEFAULTS;
    }
  });

  useEffect(() => {
    try {
      localStorage.setItem(PREFS_KEY, JSON.stringify(prefs));
    } catch {
      /* A private window, or storage disabled. Preferences are a convenience;
         losing them must not take the dashboard down with them. */
    }
  }, [prefs]);

  const set: PrefsContext["set"] = (k, v) => setPrefs((p) => ({ ...p, [k]: v }));

  return <PrefCtx.Provider value={{ ...prefs, set }}>{children}</PrefCtx.Provider>;
};
