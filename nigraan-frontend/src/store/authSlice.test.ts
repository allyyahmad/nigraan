import { describe, expect, it } from "vitest";

import type { Session } from "../types";
import reducer, { sessionStarted, signedOut } from "./authSlice";

const session = {
  user: { user_id: "u1", role: "OPERATOR" },
  csrf_token: "csrf",
  access_expires_at: "2026-10-16T03:14:00Z",
} as unknown as Session;

describe("the session in the store", () => {
  it("starts checking, with no tokens anywhere in it", () => {
    const state = reducer(undefined, { type: "init" });
    expect(state.status).toBe("checking");
    expect(Object.keys(state)).not.toContain("accessToken");
    expect(Object.keys(state)).not.toContain("refreshToken");
  });

  it("ignores a failure from before the current session began", () => {
    // The reload check of a signed-out page started at epoch 0, a sign-in
    // finished first, then the check's failure arrived.
    const signedIn = reducer(reducer(undefined, { type: "init" }), sessionStarted(session));
    const after = reducer(signedIn, signedOut({ epoch: 0 }));
    expect(after.status).toBe("signedIn");
  });

  it("applies a failure from the current session", () => {
    const signedIn = reducer(reducer(undefined, { type: "init" }), sessionStarted(session));
    expect(reducer(signedIn, signedOut({ epoch: signedIn.epoch })).status).toBe("signedOut");
  });

  it("always applies the user's own sign-out", () => {
    const signedIn = reducer(reducer(undefined, { type: "init" }), sessionStarted(session));
    const out = reducer(signedIn, signedOut());
    expect(out).toMatchObject({ status: "signedOut", user: null, csrfToken: null });
  });
});
