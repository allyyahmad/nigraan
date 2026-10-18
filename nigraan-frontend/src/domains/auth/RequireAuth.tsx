import { Navigate, Outlet, useLocation } from "react-router-dom";
import { StateBlock } from "@/design-system";
import { useAppSelector } from "@/store";
import type { Role } from "@/types";
import { HOME_ROUTE_BY_ROLE } from "@/app/shell/screens";

import { CHANGE_PASSWORD } from "./afterSignIn";

export { CHANGE_PASSWORD };

interface Props {
  allow?: readonly Role[];
}

export function RequireAuth({ allow }: Props) {
  const location = useLocation();
  const status = useAppSelector((s) => s.auth.status);
  const user = useAppSelector((s) => s.auth.user);

  // A reload has not yet heard whether the session survived; wait for the
  // answer rather than bouncing a signed-in operator through the sign-in page.
  if (status === "checking") {
    return (
      <div className="grid min-h-screen place-items-center bg-canvas font-ui">
        <StateBlock state="loading" title="Restoring your session" />
      </div>
    );
  }

  if (!user) {
    return <Navigate to="/login" state={{ from: location }} replace />;
  }

  // FR-M01-19: an administrator set this password, so nothing else opens until
  // the person has chosen their own. The server refuses the rest regardless.
  if (user.must_change_password && location.pathname !== CHANGE_PASSWORD) {
    return <Navigate to={CHANGE_PASSWORD} replace />;
  }

  if (allow && !allow.includes(user.role)) {
    // Logged in, but wrong role for this route — redirect to their home.
    return <Navigate to={HOME_ROUTE_BY_ROLE[user.role]} replace />;
  }

  return <Outlet />;
}
