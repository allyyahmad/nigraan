import { describe, expect, it } from "vitest";

import { bytes, characters, checkRules, generatePassword, meetsRules } from "./passwordCheck";

/**
 * The password rules as the page applies them while someone types (FR-M01-18),
 * which must agree with the server's (`app/auth/password_policy.py`), and the
 * first passwords an administrator hands over.
 */

describe("the password rules on the page", () => {
  it("counts characters the way the server does, not UTF-16 units", () => {
    // One emoji is two UTF-16 units but one character to Python.
    expect("🔒".length).toBe(2);
    expect(characters("🔒")).toBe(1);
  });

  it("asks for twelve characters at least", () => {
    expect(checkRules("eleven-char").longEnough).toBe(false);
    expect(checkRules("kite-river-07").longEnough).toBe(true);
  });

  it("refuses what bcrypt would cut short, measured in bytes", () => {
    const urdu = "ب".repeat(37);
    expect(characters(urdu)).toBeGreaterThanOrEqual(12);
    expect(bytes(urdu)).toBe(74);
    expect(meetsRules(urdu)).toBe(false);
  });
});

describe("a generated first password", () => {
  it("meets the rules, reads unambiguously, has a digit, and differs each time", () => {
    const seen = new Set<string>();
    for (let i = 0; i < 50; i++) {
      const p = generatePassword();
      expect(p).toMatch(/^[a-hjkmnp-z2-9]{4}(-[a-hjkmnp-z2-9]{4}){3}$/);
      expect(p).not.toMatch(/[01ilo]/);
      expect(p).toMatch(/[2-9]/);
      expect(meetsRules(p)).toBe(true);
      seen.add(p);
    }
    expect(seen.size).toBe(50);
  });
});
