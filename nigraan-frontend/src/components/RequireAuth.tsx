import { Navigate, Outlet, useLocation } from 'react-router-dom';
import { useAppSelector } from '../store';
import type { Role } from '../types';
import { HOME_ROUTE_BY_ROLE } from '../lib/utils';

interface Props {
  allow?: Role[];
}

export function RequireAuth({ allow }: Props) {
  const location = useLocation();
  const user = useAppSelector((s) => s.auth.user);

  if (!user) {
    return <Navigate to="/login" state={{ from: location }} replace />;
  }

  if (allow && !allow.includes(user.role)) {
    // Logged in, but wrong role for this route — redirect to their home.
    return <Navigate to={HOME_ROUTE_BY_ROLE[user.role]} replace />;
  }

  return <Outlet />;
}
