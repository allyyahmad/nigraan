import { createContext, useContext, useEffect, useState, type ReactNode } from "react";

interface Prefs {
  sound: boolean;
  popup: boolean;
  browser: boolean;
  showLow: boolean;
  sortBy: "priority" | "time";
}

const DEFAULTS: Prefs = { sound: true, popup: true, browser: false, showLow: false, sortBy: "priority" };
const KEY = "nigraan-prefs";

interface Ctx extends Prefs {
  set: <K extends keyof Prefs>(k: K, v: Prefs[K]) => void;
}

const PrefCtx = createContext<Ctx | undefined>(undefined);

export const PreferencesProvider = ({ children }: { children: ReactNode }) => {
  const [prefs, setPrefs] = useState<Prefs>(() => {
    try {
      const raw = localStorage.getItem(KEY);
      return raw ? { ...DEFAULTS, ...JSON.parse(raw) } : DEFAULTS;
    } catch {
      return DEFAULTS;
    }
  });

  useEffect(() => {
    try {
      localStorage.setItem(KEY, JSON.stringify(prefs));
    } catch {
      /* ignore */
    }
  }, [prefs]);

  const set: Ctx["set"] = (k, v) => setPrefs((p) => ({ ...p, [k]: v }));

  return <PrefCtx.Provider value={{ ...prefs, set }}>{children}</PrefCtx.Provider>;
};

export const usePreferences = () => {
  const c = useContext(PrefCtx);
  if (!c) throw new Error("usePreferences must be used within PreferencesProvider");
  return c;
};
