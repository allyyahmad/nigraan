import type { Location } from "react-router-dom";
import { describe, expect, it } from "vitest";

import type { User } from "@/types";

import { CHANGE_PASSWORD, SIGN_IN_CODE, afterSignIn } from "./afterSignIn";

/** Where each way of beginning a session leads: the same place from all three. */

const user = (role: User["role"], mustChange = false) =>
  ({ role, must_change_password: mustChange }) as unknown as User;
const from = (pathname?: string) =>
  ({ state: pathname ? { from: { pathname } } : null }) as unknown as Location;

describe("after signing in", () => {
  it("goes to choosing a password first when an administrator set it (FR-M01-19)", () => {
    expect(afterSignIn(user("ADMIN", true), from("/admin/accounts"))).toBe(CHANGE_PASSWORD);
  });

  it("returns to the page the person was sent away from", () => {
    expect(afterSignIn(user("ADMIN"), from("/admin/accounts"))).toBe("/admin/accounts");
  });

  it("goes home otherwise, and never back to a sign-in step", () => {
    expect(afterSignIn(user("SECURITY_COMMAND"), from())).toBe("/command");
    expect(afterSignIn(user("ADMIN"), from(SIGN_IN_CODE))).toBe("/admin");
    expect(afterSignIn(user("OPERATOR"), from("/login"))).toBe("/operator");
  });
});
