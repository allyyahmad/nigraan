import type { Location } from "react-router-dom";

import { HOME_ROUTE_BY_ROLE } from "@/app/shell/screens";
import type { User } from "@/types";

/** Where the screens between the password and the console live (FR-M01-12). */
/** Asking for a reset link by email, and the page an emailed link opens. */
export const FORGOT_PASSWORD = "/forgot-password";
export const SET_PASSWORD = "/set-password";
export const SIGN_IN_CODE = "/sign-in/code";
export const SIGN_IN_AUTHENTICATOR = "/sign-in/authenticator";
export const CHANGE_PASSWORD = "/change-password";

/** What the sign-in page hands the second-factor pages. */
export interface SignInState {
  name?: string;
  from?: { pathname?: string };
}

/**
 * Where a person goes once the session has begun, from whichever screen began
 * it: choosing a password if an administrator set theirs (FR-M01-19), else the
 * page they were sent away from, else their home.
 */
export function afterSignIn(user: User, location: Location): string {
  if (user.must_change_password) return CHANGE_PASSWORD;
  const intended = (location.state as SignInState | null)?.from?.pathname;
  const skip = new Set(["/login", SIGN_IN_CODE, SIGN_IN_AUTHENTICATOR]);
  return intended && !skip.has(intended) ? intended : HOME_ROUTE_BY_ROLE[user.role];
}
