import type { Role } from "@/types";

/**
 * The console's screens and who may open each (FR-M01-02, FR-M13-01).
 *
 * One list, read by both the routes (`App.tsx`) and the navigation
 * (`StatusBar`), so a screen cannot be reachable without appearing in the
 * navigation or listed there without its route guard. The server enforces
 * every one of these on each request; the client only spares people a door
 * they would be refused at.
 */
export interface Screen {
  path: string;
  label: string;
  allow: readonly Role[];
}

export const SCREENS = [
  { path: "/operator", label: "Console", allow: ["OPERATOR", "ADMIN"] },
  { path: "/command", label: "Command", allow: ["SECURITY_COMMAND", "ADMIN"] },
  { path: "/analytics", label: "Analytics", allow: ["SOCIETY_MANAGER", "SECURITY_COMMAND", "ADMIN"] },
  { path: "/admin", label: "Admin", allow: ["ADMIN"] },
] as const satisfies readonly Screen[];

export type ScreenPath = (typeof SCREENS)[number]["path"];

export function screen(path: ScreenPath): Screen {
  return SCREENS.find((s) => s.path === path)!;
}

export function screensFor(role: Role): Screen[] {
  return SCREENS.filter((s) => (s.allow as readonly Role[]).includes(role));
}

/**
 * Each role's home, where sign-in and the root send it (WORKFLOW_v2 §A1). A
 * field guard has none on the web: the mobile app is theirs.
 */
export const HOME_ROUTE_BY_ROLE: Record<Role, string> = {
  OPERATOR: "/operator",
  SECURITY_COMMAND: "/command",
  FIELD_GUARD: "/login",
  ADMIN: "/admin",
  SOCIETY_MANAGER: "/analytics",
};

/** The roles allowed to list incidents (`GET /incidents`), and so to see the pending count and banners. */
export const INCIDENT_ROLES: ReadonlySet<Role> = new Set(["OPERATOR", "SECURITY_COMMAND", "ADMIN"]);

export const ROLE_LABEL: Record<Role, string> = {
  OPERATOR: "Operator",
  SECURITY_COMMAND: "Security command",
  FIELD_GUARD: "Field guard",
  ADMIN: "Administrator",
  SOCIETY_MANAGER: "Society manager",
};
