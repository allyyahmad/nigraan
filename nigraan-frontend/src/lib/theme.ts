/**
 * Site-wide theme system.
 * - Default: dark (the SRS-mandated control-room mode for operators).
 * - Persisted to localStorage so the choice survives reload.
 * - Applied via the `light` class on <html> (default = dark, no class).
 */

export type Theme = 'light' | 'dark';

const STORAGE_KEY = 'nigraan.theme';

export function getStoredTheme(): Theme {
  if (typeof window === 'undefined') return 'dark';
  try {
    const t = window.localStorage.getItem(STORAGE_KEY);
    if (t === 'light' || t === 'dark') return t;
  } catch {
    /* ignore */
  }
  return 'dark';
}

export function applyTheme(theme: Theme) {
  if (typeof document === 'undefined') return;
  const root = document.documentElement;
  if (theme === 'light') root.classList.add('light');
  else root.classList.remove('light');
  try {
    window.localStorage.setItem(STORAGE_KEY, theme);
  } catch {
    /* ignore */
  }
}
