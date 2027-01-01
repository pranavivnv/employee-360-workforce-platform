import { lazy, Suspense } from "react";
import { Navigate, Route, Routes } from "react-router-dom";

import { useAuth } from "../auth/AuthContext";
import CEODashboardLayout from "../layouts/CEODashboardLayout";
import AppLayout from "../layouts/AppLayout";
import ForbiddenPage from "../pages/ForbiddenPage";
import LoginPage, { getRoleHome } from "../pages/LoginPage";
import NotFoundPage from "../pages/NotFoundPage";
import RoleHomePage from "../pages/RoleHomePage";
import { RequireAuth, RequireRole } from "./RequireAuth";

const CEODashboardPage = lazy(() => import("../pages/CEODashboardPage"));

function RoleHomeRedirect() {
  const { user } = useAuth();
  return <Navigate to={getRoleHome(user?.role_names ?? [])} replace />;
}

export default function AppRoutes() {
  return (
    <Routes>
      <Route path="/login" element={<LoginPage />} />
      <Route path="/forbidden" element={<ForbiddenPage />} />
      <Route element={<AppLayout />}>
        <Route element={<RequireAuth />}>
          <Route index element={<RoleHomeRedirect />} />
          <Route element={<RequireRole role="CEO" />}>
            <Route path="ceo/*" element={<CEODashboardLayout />}>
              <Route
                index
                element={
                  <Suspense fallback={<div className="auth-loading" role="status">Loading dashboard…</div>}>
                    <CEODashboardPage />
                  </Suspense>
                }
              />
              <Route path="*" element={<Navigate to="/ceo" replace />} />
            </Route>
          </Route>
          <Route element={<RequireRole role="HR" />}>
            <Route path="hr/*" element={<RoleHomePage role="HR" />} />
          </Route>
          <Route element={<RequireRole role="MANAGER" />}>
            <Route path="manager/*" element={<RoleHomePage role="Manager" />} />
          </Route>
          <Route element={<RequireRole role="EMPLOYEE" />}>
            <Route path="employee/*" element={<RoleHomePage role="Employee" />} />
          </Route>
        </Route>
        <Route path="*" element={<NotFoundPage />} />
      </Route>
    </Routes>
  );
}
