/**
 * Interface text follows the voice rules in DESIGN_SYSTEM.md §10, checked here
 * rather than trusted to review.
 *
 * No em or en dashes in anything a user can read: they are the most
 * recognisable mark of generated copy, and a full stop, comma, colon or "at"
 * says the same thing plainly. Every string, template and JSX text node in the
 * app is checked, and the page title and description in `index.html`.
 * Comments are not interface text and are left alone.
 */

import { describe, expect, it } from "vitest";

import indexHtml from "/index.html?raw";

import { SOURCES, textsIn } from "./sources";

const DASH = /[–—]/;

function dashed(path: string, source: string): string[] {
  return textsIn(path, source)
    .filter(({ text }) => DASH.test(text))
    .map(({ line, text }) => `${path}:${line}  ${text.trim().slice(0, 80)}`);
}

describe("interface copy", () => {
  it("scans the whole app", () => {
    expect(Object.keys(SOURCES).length).toBeGreaterThan(100);
  });

  it("has no em or en dashes in any user-visible string", () => {
    const offenders = Object.entries(SOURCES).flatMap(([path, source]) => dashed(path, source));
    expect(offenders).toEqual([]);
  });

  it("has no em or en dashes in the page title or description", () => {
    const visible = indexHtml.replace(/<!--[\s\S]*?-->/g, "");
    expect(DASH.test(visible), "index.html").toBe(false);
  });

  it("catches a dash in JSX text, a string and a template", () => {
    const sample = 'const a = "x — y"; const b = `p ${a} – q`; const c = <p>one — two</p>;';
    expect(dashed("sample.tsx", sample)).toHaveLength(3);
  });
});
