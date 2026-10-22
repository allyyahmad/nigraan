import { describe, expect, it } from "vitest";

import { unitLevel } from "./sound";

describe("alert sound levels", () => {
  it("starts a looping CRITICAL at half amplitude and rises to full on the fourth wail", () => {
    const levels = [0, 1, 2, 3].map((n) => unitLevel("critical", n));
    expect(levels[0]).toBe(0.5);
    expect(levels[1]).toBeGreaterThan(levels[0]);
    expect(levels[2]).toBeGreaterThan(levels[1]);
    expect(levels[3]).toBeCloseTo(1, 2);
  });

  it("never exceeds full level however long the siren is ignored", () => {
    for (let n = 0; n < 1000; n++) expect(unitLevel("critical", n)).toBeLessThanOrEqual(1);
  });

  it("plays the chime and the escalation at their designed level every time", () => {
    for (const n of [0, 5]) {
      expect(unitLevel("high", n)).toBe(1);
      expect(unitLevel("escalation", n)).toBe(1);
    }
  });
});
