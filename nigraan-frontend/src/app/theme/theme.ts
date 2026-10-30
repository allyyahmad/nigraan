/**
 * Site-wide theme.
 *
 * - Dark by default: the control-room mode the SRS asks of the operator console.
 * - Persisted in `localStorage`, a per-browser convenience, so the choice
 *   survives a reload.
 * - Applied as `data-theme` on <html> (DESIGN_SYSTEM.md §3): `light`, or no
 *   attribute for dark. On <html> rather than a wrapper, so dialogs and menus
 *   that portal into <body> inherit it without being told.
 */

export type Theme = "light" | "dark";

const STORAGE_KEY = "nigraan.theme";

export function getStoredTheme(): Theme {
  if (typeof window === "undefined") return "dark";
  try {
    const t = window.localStorage.getItem(STORAGE_KEY);
    if (t === "light" || t === "dark") return t;
  } catch {
    /* storage unavailable: use the default */
  }
  return "dark";
}

export function applyTheme(theme: Theme) {
  if (typeof document === "undefined") return;
  const root = document.documentElement;
  if (theme === "light") root.dataset.theme = "light";
  else delete root.dataset.theme;
  try {
    window.localStorage.setItem(STORAGE_KEY, theme);
  } catch {
    /* storage unavailable: the choice lasts until reload */
  }
}
