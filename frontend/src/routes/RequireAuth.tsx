import { Navigate, Outlet, useLocation } from "react-router-dom";

import { useAuth } from "../auth/AuthContext";
import type { AppRole } from "../types/auth";

export function RequireAuth() {
  const { user, isLoading } = useAuth();
  const location = useLocation();

  if (isLoading) return <div className="auth-loading" role="status">Checking your session…</div>;
  if (!user) return <Navigate to="/login" replace state={{ from: location }} />;
  return <Outlet />;
}

export function RequireRole({ role }: { role: AppRole }) {
  const { user } = useAuth();
  if (!user?.role_names.some((name) => name.trim().toUpperCase() === role)) {
    return <Navigate to="/forbidden" replace />;
  }
  return <Outlet />;
}
