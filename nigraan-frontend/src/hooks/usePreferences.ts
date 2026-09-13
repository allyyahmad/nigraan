import { useContext } from "react";

import { PrefCtx } from "@/contexts/preferences";

/** Operator preferences. Throws outside the provider, because a silent default
 *  would make a muted alert sound look like a working one. */
export const usePreferences = () => {
  const c = useContext(PrefCtx);
  if (!c) throw new Error("usePreferences must be used within PreferencesProvider");
  return c;
};
