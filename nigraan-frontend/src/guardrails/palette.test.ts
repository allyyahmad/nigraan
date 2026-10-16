/**
 * No Tailwind default-palette colours (FRONTEND_PLAN.md §4): `bg-blue-500`,
 * `text-gray-400`, `bg-black` and their kind say nothing about meaning. Colour
 * comes from the semantic tokens (`bg-canvas`, `text-sev-critical`), so a hue
 * on screen always means something.
 *
 * The legacy files below predate the rule. Each is rebuilt or deleted by a
 * later phase, and the list may only shrink: the test also fails when a listed
 * file no longer uses the palette, so the entry has to be removed.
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

const F1_PRIMITIVES = "F1 replaces the shadcn primitives with the design system";
const F2 = "F2 rebuilds the operator console";
const F3 = "F3 rebuilds the command map and zone editor";

/** Files that used the default palette when the rule arrived, and the phase that removes each. */
const LEGACY: Record<string, string> = {
  "/src/components/ui/alert-dialog.tsx": F1_PRIMITIVES,
  "/src/components/ui/dialog.tsx": F1_PRIMITIVES,
  "/src/components/ui/drawer.tsx": F1_PRIMITIVES,
  "/src/components/ui/sheet.tsx": F1_PRIMITIVES,
  "/src/components/ui/toast.tsx": F1_PRIMITIVES,
  "/src/pages/LoginPage.tsx": "F1 rebuilds sign-in for cookie auth (B1)",
  "/src/pages/LandingPage.tsx": "F1 takes the marketing page out of the console; F8 builds the project page",
  "/src/modules/operator/AlertPopup.tsx": F2,
  "/src/modules/operator/CameraTile.tsx": F2,
  "/src/modules/operator/EvidencePanel.tsx": F2,
  "/src/modules/operator/FocusedCameraDialog.tsx": F2,
  "/src/modules/operator/zones/PolygonCanvas.tsx": F3,
  "/src/modules/command/IncidentDetailTabs.tsx": F3,
  "/src/modules/command/IncidentReport.tsx": F3,
  "/src/pages/CommandPage.tsx": F3,
};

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
