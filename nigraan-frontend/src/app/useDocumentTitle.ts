import { useEffect } from "react";

const APP = "Nigraan";

/**
 * The browser tab names the screen: "Sign in · Nigraan". An operator with the
 * console, a record and the review open in three tabs can tell them apart.
 * Goes back to the bare name when the screen goes, so a screen without a
 * title of its own never shows the last one's.
 */
export function useDocumentTitle(screen: string) {
  useEffect(() => {
    document.title = `${screen} · ${APP}`;
    return () => {
      document.title = APP;
    };
  }, [screen]);
}
