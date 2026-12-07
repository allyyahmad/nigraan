import { describe, expect, it } from "vitest";

import { signInError } from "./signInError";

describe("sign-in errors, in one short line", () => {
  it("does not say which of email or password was wrong", () => {
    expect(signInError({ status: 401, data: { detail: "Invalid credentials" } })).toEqual({
      message: "Email or password is incorrect.",
      credentials: true,
    });
  });

  it("never says an account is locked: the server answers that as a wrong password", () => {
    const { message } = signInError({ status: 401, data: { detail: "Invalid credentials" } });
    expect(message).not.toMatch(/\block(ed)?\b/i);
  });

  it("tells a rate-limited room to wait rather than retry", () => {
    expect(signInError({ status: 429, data: { detail: "Too many" } }).message).toMatch(/wait a minute/i);
  });

  it("separates a deactivated account and an unreachable server from bad credentials", () => {
    const disabled = signInError({ status: 403, data: { detail: "Account is disabled" } });
    expect(disabled.message).toMatch(/deactivated/);
    expect(disabled.credentials).toBeUndefined();
    expect(signInError({ status: "FETCH_ERROR" }).message).toMatch(/cannot reach/i);
  });
});
