import { createContext } from "react";

/**
 * The preferences context and its shape, apart from the provider component.
 *
 * **Split out because a file that exports both a component and a hook breaks
 * Fast Refresh**, and `react-refresh/only-export-components` says so. That was
 * one of three errors standing between this repo and a lint step CI could
 * actually run — the frontend has had an `eslint` script since the beginning
 * and the workflow never called it, so nothing enforced what the config
 * described.
 */
export interface Prefs {
  sound: boolean;
  popup: boolean;
  browser: boolean;
  showLow: boolean;
  sortBy: "priority" | "time";
}

export interface PrefsContext extends Prefs {
  set: <K extends keyof Prefs>(k: K, v: Prefs[K]) => void;
}

export const DEFAULTS: Prefs = {
  sound: true,
  popup: true,
  browser: false,
  showLow: false,
  sortBy: "priority",
};

export const PREFS_KEY = "nigraan-prefs";

export const PrefCtx = createContext<PrefsContext | undefined>(undefined);
