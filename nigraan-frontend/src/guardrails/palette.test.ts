/**
 * No Tailwind default-palette colours (FRONTEND_PLAN.md §4): `bg-blue-500`,
 * `text-gray-400`, `bg-black` and their kind say nothing about meaning. Colour
 * comes from the semantic tokens (`bg-canvas`, `text-sev-critical`), so a hue
 * on screen always means something.
 *
 * The default palette is also gone from `tailwind.config.js`, so a palette
 * class renders as nothing; this catches it in review instead of on screen.
 */

import { describe, expect, it } from "vitest";

import { SOURCES, textsIn } from "./sources";

const HUES =
  "slate|gray|zinc|neutral|stone|red|orange|amber|yellow|lime|green|emerald|teal|cyan|sky|blue|indigo|violet|purple|fuchsia|pink|rose";
const UTILITIES =
  "bg|text|border|ring|ring-offset|from|to|via|fill|stroke|outline|divide|placeholder|shadow|decoration|accent|caret";
const PALETTE = new RegExp(
  `(?<=^|[\\s:])(?:${UTILITIES})-(?:(?:${HUES})-(?:50|[1-9]00|950)|black|white)(?:/\\d+)?(?=$|\\s)`,
  "g",
);

/**
 * Files that used the default palette when the rule arrived, and the phase that
 * removes each. **Empty since F1 part 3**, which took the palette out of the
 * Tailwind config, moved footage to the `video` tokens and the last stray
 * colour to semantic ones. It stays as the place an exception would have to be
 * argued for, in review, by name.
 */
const LEGACY: Record<string, string> = {};

function paletteUse(): Map<string, string[]> {
  const found = new Map<string, string[]>();
  for (const [path, source] of Object.entries(SOURCES)) {
    const hits = textsIn(path, source).flatMap(({ text }) => text.match(PALETTE) ?? []);
    if (hits.length) found.set(path, hits);
  }
  return found;
}

describe("semantic colour only", () => {
  it("no file outside the legacy list uses a default-palette colour", () => {
    const offenders = [...paletteUse()]
      .filter(([path]) => !(path in LEGACY))
      .map(([path, hits]) => `${path}: ${[...new Set(hits)].join(" ")}`);
    expect(offenders).toEqual([]);
  });

  it("the legacy list only names files that still need it", () => {
    const using = paletteUse();
    expect(Object.keys(LEGACY).filter((path) => !using.has(path))).toEqual([]);
  });

  it("recognises palette classes and leaves semantic ones alone", () => {
    const sample = "bg-blue-500 text-ink hover:bg-black/40 ring-sev-high/40 text-white";
    expect(sample.match(PALETTE)).toEqual(["bg-blue-500", "bg-black/40", "text-white"]);
  });
});
