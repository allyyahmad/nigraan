import { describe, expect, it } from "vitest";

import { linkToken } from "./linkToken";

describe("the token from an emailed link", () => {
  const token = "tO52rh67Cisbs87iZx6aRZRbtiTPz6WgMyiUolWCdso";

  it("is what follows the #", () => {
    expect(linkToken(`#${token}`)).toBe(token);
  });

  it("drops what a mail client or a person added after it", () => {
    expect(linkToken(`#${token}.`)).toBe(token);
    expect(linkToken(`#${token}%20`)).toBe(token);
  });

  it("is empty when there is none, or it is too short to be one", () => {
    expect(linkToken("")).toBe("");
    expect(linkToken("#")).toBe("");
    expect(linkToken("#abc")).toBe("");
  });
});
