import { describe, expect, it } from "vitest";

import type { Role } from "@/types";

import { HOME_ROUTE_BY_ROLE, INCIDENT_ROLES, SCREENS, screensFor } from "./screens";

const WEB_ROLES: Role[] = ["OPERATOR", "SECURITY_COMMAND", "ADMIN", "SOCIETY_MANAGER"];

describe("screens and roles (FR-M01-02)", () => {
  it("sends every web role home to a screen it may open", () => {
    for (const role of WEB_ROLES) {
      expect(screensFor(role).map((s) => s.path)).toContain(HOME_ROUTE_BY_ROLE[role]);
    }
  });

  it("gives a field guard no web screens", () => {
    expect(screensFor("FIELD_GUARD")).toEqual([]);
  });

  it("keeps the admin screen to administrators", () => {
    expect(SCREENS.find((s) => s.path === "/admin")?.allow).toEqual(["ADMIN"]);
  });

  it("never asks for incidents for a role the API refuses them to", () => {
    expect(INCIDENT_ROLES.has("SOCIETY_MANAGER")).toBe(false);
    expect(INCIDENT_ROLES.has("FIELD_GUARD")).toBe(false);
  });
});
