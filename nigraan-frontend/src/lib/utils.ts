import type { Role } from "../types";

/** The design system's class joiner, which knows its type roles and radii (`design-system/cx.ts`). */
export { cx as cn } from "../design-system/cx";

/** Role → default landing route. Matches WORKFLOW_v2 §A1. */
export const HOME_ROUTE_BY_ROLE: Record<Role, string> = {
  OPERATOR: "/operator",
  SECURITY_COMMAND: "/command",
  FIELD_GUARD: "/login", // guards use the mobile app, not the web — bounce back
  ADMIN: "/admin",
  SOCIETY_MANAGER: "/analytics",
};
