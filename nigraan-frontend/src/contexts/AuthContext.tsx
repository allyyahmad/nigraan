import { useMemo } from "react";
import { useAppSelector } from "@/store";
import { useSignOutMutation } from "@/store/api/authApi";

/**
 * Compatibility shim for components migrated from the operator-dashboard
 * scaffold. The previous codebase used a Supabase-backed AuthContext;
 * this adapter exposes the same shape but reads/writes Redux Toolkit state.
 *
 * Authoritative session state lives in `store/authSlice.ts`.
 * Authoritative login mutation lives in `store/api/authApi.ts`.
 *
 * This file is INTENTIONALLY just a hook — no Provider, no React context.
 * Components that previously called `useAuth()` get the same shape.
 */

export interface OperatorProfile {
  id: string;
  full_name: string | null;
  badge: string | null;
  role_title: string | null;
  shift: string | null;
  avatar_url: string | null;
}

export const useAuth = () => {
  const user = useAppSelector((s) => s.auth.user);
  const [endSession] = useSignOutMutation();

  return useMemo(() => {
    const profile: OperatorProfile | null = user
      ? {
          id: user.user_id,
          full_name: user.full_name,
          badge: user.badge_number,
          role_title:
            user.role === "OPERATOR"
              ? "Surveillance Operator"
              : user.role === "SECURITY_COMMAND"
                ? "Security Command"
                : user.role === "ADMIN"
                  ? "Administrator"
                  : user.role === "SOCIETY_MANAGER"
                    ? "Society Manager"
                    : "On-Site Guard",
          shift: "Day shift (08:00 to 20:00)",
          avatar_url: null,
        }
      : null;

    return {
      user: user ? { id: user.user_id, email: user.email } : null,
      profile,
      loading: false,
      // Server-side: the refresh token is revoked and the cookies expired. Until
      // F1 this only cleared the tab's state and left the refresh token live
      // for seven days.
      signOut: async () => {
        await endSession().catch(() => undefined);
      },
      refreshProfile: async () => {
        // No-op in mock mode; real implementation will refetch via RTK Query.
      },
    };
  }, [user, endSession]);
};
