/**
 * The token values, read from `tokens.css` itself.
 *
 * One parser, used by the specimen to print the measured contrast beside each
 * swatch and by `tokens.contrast.test.ts` to fail CI when a pair drops below
 * its threshold — so the page and the build always measure the same thing,
 * and neither keeps a second copy of the palette that could drift.
 */

import { parseTriplet, type RGB } from "./contrast";
import css from "./tokens.css?raw";

export type Theme = "dark" | "light";

export function themeTokens(theme: Theme, source: string = css): Record<string, RGB> {
  const selector = `[data-theme="${theme}"]`.replace(/[[\]"]/g, "\\$&");
  const match = source.match(new RegExp(`${selector}\\s*\\{([^}]*)\\}`));
  if (!match) throw new Error(`no [data-theme="${theme}"] block in tokens.css`);
  const tokens: Record<string, RGB> = {};
  for (const [, name, value] of match[1].matchAll(/--n-([a-z-]+):\s*([0-9 ]+);/g)) {
    tokens[name] = parseTriplet(value);
  }
  return tokens;
}
