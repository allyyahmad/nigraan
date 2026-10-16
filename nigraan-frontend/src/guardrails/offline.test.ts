/**
 * Nothing the console needs may come from the internet (NFR-PART-1): it has to
 * keep working with the link physically unplugged. Fonts, icons, sounds and map
 * tiles ship with the app.
 *
 * Checked: `index.html` loads nothing from another origin, no stylesheet
 * imports from one, and no source string names one, except links a user may
 * follow (they load nothing) and the legacy entries below, which may only
 * shrink.
 */

import { describe, expect, it } from "vitest";

import indexHtml from "/index.html?raw";

import { SOURCES, STYLESHEETS, textsIn } from "./sources";

const URL = /https?:\/\/[^\s"'`)]+/g;
const LOCAL = /^https?:\/\/(localhost|127\.0\.0\.1)(:|\/|$)/;

/** Hyperlinks a user may follow. Nothing is loaded from them. */
const LINKS: Record<string, string> = {
  "https://www.openstreetmap.org/copyright": "map data attribution, which the licence requires",
  "http://www.w3.org/2000/svg": "the SVG namespace, an identifier rather than a request",
};

/** Known violations, each owned by the phase that removes it. Remove an entry when its URL is gone. */
const LEGACY: Record<string, string> = {
  "https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png":
    "F3 replaces internet map tiles with self-hosted ones",
};

function urlsInSources(): Map<string, string[]> {
  const found = new Map<string, string[]>();
  for (const [path, source] of Object.entries(SOURCES)) {
    for (const { line, text } of textsIn(path, source)) {
      for (const url of text.match(URL) ?? []) {
        if (LOCAL.test(url)) continue;
        found.set(url, [...(found.get(url) ?? []), `${path}:${line}`]);
      }
    }
  }
  return found;
}

describe("works with the internet link down (NFR-PART-1)", () => {
  it("index.html loads nothing from another origin", () => {
    const html = indexHtml.replace(/<!--[\s\S]*?-->/g, "");
    expect(html.match(/(?:href|src)\s*=\s*["']https?:\/\/[^"']+/g) ?? []).toEqual([]);
  });

  it("no stylesheet imports from another origin", () => {
    const offenders = Object.entries(STYLESHEETS).flatMap(([path, css]) =>
      (css.match(/(?:@import\s+(?:url\()?|url\()\s*["']?https?:\/\/[^"')\s]+/g) ?? []).map(
        (m) => `${path}: ${m}`,
      ),
    );
    expect(offenders).toEqual([]);
  });

  it("no source string names an outside origin, beyond links and the legacy list", () => {
    const unexpected = [...urlsInSources()]
      .filter(([url]) => !(url in LINKS) && !(url in LEGACY))
      .map(([url, where]) => `${url}  (${where.join(", ")})`);
    expect(unexpected).toEqual([]);
  });

  it("the legacy list only names URLs still in the code", () => {
    const present = urlsInSources();
    expect(Object.keys(LEGACY).filter((url) => !present.has(url))).toEqual([]);
  });
});
