/**
 * The approved palette stays readable — measured, in CI, from the CSS itself.
 *
 * Every value in `tokens.css` was chosen against a number, and those numbers
 * are only as good as the next edit. This parses the real stylesheet and fails
 * if any pair drops below its WCAG threshold, if a token exists in one theme
 * and not the other, or if any token other than CRITICAL drifts into red —
 * "red belongs to CRITICAL alone" is a rule here, not a convention.
 */

import { describe, expect, it } from "vitest";

// Read through Vite as raw text — the real files, independent of the working
// directory and of the test environment's notion of `import.meta.url`.
import tailwind from "../../tailwind.config.js?raw";
import { blend, contrast, type RGB } from "./contrast";
import { themeTokens } from "./tokens";
import css from "./tokens.css?raw";

const THEMES = { dark: themeTokens("dark", css), light: themeTokens("light", css) };
const SURFACES = ["canvas", "panel", "raised"] as const;
const TEXT = [
  "ink",
  "ink-muted",
  "action",
  "sev-critical",
  "sev-high",
  "sev-medium",
  "sev-low",
  "cam-healthy",
  "cam-degraded",
  "cam-offline",
] as const;

function hsl([r, g, b]: RGB): { h: number; s: number; l: number } {
  const [rr, gg, bb] = [r / 255, g / 255, b / 255];
  const max = Math.max(rr, gg, bb);
  const min = Math.min(rr, gg, bb);
  const l = (max + min) / 2;
  if (max === min) return { h: 0, s: 0, l };
  const d = max - min;
  const s = l > 0.5 ? d / (2 - max - min) : d / (max + min);
  const h =
    max === rr
      ? ((gg - bb) / d + (gg < bb ? 6 : 0)) * 60
      : max === gg
        ? ((bb - rr) / d + 2) * 60
        : ((rr - gg) / d + 4) * 60;
  return { h, s, l };
}

describe("tokens.css", () => {
  it("parses a full set of tokens for each theme", () => {
    expect(Object.keys(THEMES.dark).length).toBeGreaterThanOrEqual(15);
  });

  it("defines exactly the same tokens in both themes", () => {
    expect(Object.keys(THEMES.light).sort()).toEqual(Object.keys(THEMES.dark).sort());
  });

  it("defines every token the Tailwind config refers to", () => {
    const referenced = [...tailwind.matchAll(/var\(--n-([a-z-]+)\)/g)].map((m) => m[1]);
    expect(referenced.length).toBeGreaterThan(10);
    for (const name of referenced) expect(THEMES.dark, `--n-${name}`).toHaveProperty(name);
  });
});

describe.each(Object.entries(THEMES))("%s theme contrast", (_, t) => {
  it.each(TEXT)("%s reads at 4.5:1 or better on every surface", (name) => {
    for (const s of SURFACES) {
      expect(contrast(t[name], t[s]), `${name} on ${s}`).toBeGreaterThanOrEqual(4.5);
    }
  });

  it.each(["line-strong", "focus"] as const)(
    "%s, a control boundary, reaches 3:1 on every surface",
    (name) => {
      for (const s of SURFACES) {
        expect(contrast(t[name], t[s]), `${name} on ${s}`).toBeGreaterThanOrEqual(3);
      }
    },
  );

  it("text over footage reads at 4.5:1, even through a 60% scrim of the video colour", () => {
    expect(contrast(t["on-video"], t.video)).toBeGreaterThanOrEqual(4.5);
    // Overlays sit on video that may be bright in places; the chip under the
    // text is the video colour at 60%, laid over white as the worst case.
    expect(contrast(t["on-video"], blend(t.video, [255, 255, 255], 0.6))).toBeGreaterThanOrEqual(3);
  });

  it("text on the action colour (the main button) reads at 4.5:1", () => {
    expect(contrast(t["on-action"], t.action)).toBeGreaterThanOrEqual(4.5);
  });

  it("text on the filled CRITICAL badge reads at 4.5:1", () => {
    expect(contrast(t["on-critical"], t["sev-critical"])).toBeGreaterThanOrEqual(4.5);
  });

  it.each(["sev-high", "sev-medium"] as const)(
    "%s text still reads on its own 10%% tint, on panel and raised",
    (name) => {
      for (const s of ["panel", "raised"] as const) {
        const tint = blend(t[name], t[s], 0.1);
        expect(contrast(t[name], tint), `${name} on its tint over ${s}`).toBeGreaterThanOrEqual(4.5);
      }
    },
  );

  it("reserves red for CRITICAL alone", () => {
    const reds = Object.entries(t)
      .filter(([name]) => name !== "sev-critical")
      .filter(([, rgb]) => {
        const { h, s, l } = hsl(rgb);
        return (h < 20 || h > 340) && s > 0.35 && l > 0.15 && l < 0.9;
      })
      .map(([name]) => name);
    expect(reds).toEqual([]);
  });
});
