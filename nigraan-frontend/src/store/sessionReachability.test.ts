import { describe, expect, it } from "vitest";

import { isRefusal } from "./baseApi";

/**
 * Only a server that answers "no" ends a session. A console signed its
 * operator out whenever the API restarted, because a refresh nobody answered
 * read the same as one the server refused.
 */
describe("isRefusal", () => {
  it("is a refusal when the server answers 401 or 403", () => {
    expect(isRefusal({ status: 401, data: { detail: "Not signed in" } })).toBe(true);
    expect(isRefusal({ status: 403, data: { detail: "Session revoked" } })).toBe(true);
  });

  it("is not a refusal when nothing answered", () => {
    expect(isRefusal({ status: "FETCH_ERROR", error: "TypeError: Failed to fetch" })).toBe(false);
    expect(isRefusal({ status: "TIMEOUT_ERROR", error: "AbortError" })).toBe(false);
    expect(isRefusal(undefined)).toBe(false);
  });

  it("is not a refusal when the proxy or the server failed", () => {
    for (const status of [500, 502, 503, 504]) expect(isRefusal({ status, data: null })).toBe(false);
  });
});
