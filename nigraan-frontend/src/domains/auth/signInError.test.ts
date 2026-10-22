import { describe, expect, it } from "vitest";

import { signInError } from "./signInError";

describe("sign-in errors (FR-M01-04: said plainly)", () => {
  it("names the time a lockout or delay ends, in Pakistan time", () => {
    const message = signInError({
      status: 403,
      data: { detail: "Account locked until 2026-10-15T22:14:30+00:00" },
    });
    expect(message).toContain("03:14:30");
    expect(message).toContain("administrator");
  });

  it("tells a rate-limited room to wait rather than retry", () => {
    expect(signInError({ status: 429, data: { detail: "Too many" } })).toMatch(/wait a minute/i);
  });

  it("does not say which of email or password was wrong", () => {
    expect(signInError({ status: 401, data: { detail: "Invalid credentials" } })).toBe(
      "Email or password is incorrect.",
    );
  });

  it("separates a deactivated account and an unreachable server from bad credentials", () => {
    expect(signInError({ status: 403, data: { detail: "Account is disabled" } })).toMatch(
      /deactivated this account/,
    );
    expect(signInError({ status: "FETCH_ERROR" })).toMatch(/cannot reach/i);
  });
});
