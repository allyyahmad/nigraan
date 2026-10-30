/**
 * Raw hex colours are rejected by ESLint (`eslint.config.js`), except in the
 * legacy files listed in `legacy-hex.json`. ESLint cannot tell when an
 * exemption has outlived its file's last hex value, so this test does: the
 * list may only shrink.
 */

import { describe, expect, it } from "vitest";

import legacyText from "./legacy-hex.json?raw";
import { SOURCES, textsIn } from "./sources";

const HEX = /#[0-9a-fA-F]{3}(?:[0-9a-fA-F]{3}(?:[0-9a-fA-F]{2})?)?\b/;
const LEGACY: Record<string, string> = JSON.parse(legacyText);

describe("raw hex colours", () => {
  it("every legacy exemption names a file that exists and still uses one", () => {
    const stale = Object.keys(LEGACY).filter((path) => {
      const source = SOURCES[`/${path}`];
      return source === undefined || !textsIn(path, source).some(({ text }) => HEX.test(text));
    });
    expect(stale).toEqual([]);
  });

  it("every exemption says which phase removes it", () => {
    expect(Object.values(LEGACY).every((owner) => /^F\d\b/.test(owner))).toBe(true);
  });
});
