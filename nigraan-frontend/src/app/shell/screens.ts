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
  /**
   * `wall`: a working surface that fills the window (the camera grid, the
   * map), so the banners above it span the window too. `page`: a column of
   * `PAGE` width, and the banners line up with it.
   */
  layout: "wall" | "page";
  /** `false`: reached by a link (an incident's record), not from the navigation. */
  nav?: boolean;
}

export const SCREENS = [
  { path: "/operator", label: "Console", allow: ["OPERATOR", "ADMIN"], layout: "wall" },
  { path: "/command", label: "Command", allow: ["SECURITY_COMMAND", "ADMIN"], layout: "wall" },
  {
    path: "/analytics",
    label: "Analytics",
    allow: ["SOCIETY_MANAGER", "SECURITY_COMMAND", "ADMIN"],
    layout: "wall",
  },
  { path: "/admin", label: "Admin", allow: ["ADMIN"], layout: "page" },
  {
    path: "/assistant",
    label: "Assistant",
    allow: ["OPERATOR", "SECURITY_COMMAND", "SOCIETY_MANAGER", "ADMIN"],
    layout: "page",
  },
  {
    path: "/incidents",
    label: "Incident",
    allow: ["OPERATOR", "SECURITY_COMMAND", "ADMIN"],
    layout: "page",
    nav: false,
  },
  {
    path: "/status",
    label: "Status",
    allow: ["OPERATOR", "SECURITY_COMMAND", "SOCIETY_MANAGER", "ADMIN"],
    layout: "page",
  },
] as const satisfies readonly Screen[];

/** The column a `page` screen sits in, and its banners with it. */
export const PAGE = "mx-auto w-full max-w-[1280px] px-8";

/** The screen a path belongs to, if any: `/admin/accounts` belongs to `/admin`. */
export function screenAt(pathname: string): Screen | undefined {
  return SCREENS.find((s) => pathname === s.path || pathname.startsWith(`${s.path}/`));
}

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
