import { BarChart3, Building2, ChevronRight } from "lucide-react";
import { NavLink, Outlet } from "react-router-dom";

import AppHeader from "../components/AppHeader";

export default function CEODashboardLayout() {
  return (
    <div className="dashboard-shell">
      <aside className="dashboard-sidebar">
        <div className="sidebar-brand">
          <div className="sidebar-brand-mark">360</div>
          <div>
            <p className="text-sm font-semibold text-white">Employee 360°</p>
            <p className="mt-0.5 text-[10px] tracking-wide text-indigo-200">WORKFORCE INTELLIGENCE</p>
          </div>
        </div>
        <p className="sidebar-section-label">Workspace</p>
        <NavLink to="/ceo" end className={({ isActive }) => `sidebar-link${isActive ? " sidebar-link-active" : ""}`}>
          <BarChart3 aria-hidden="true" size={17} />
          <span>Dashboard</span>
          <ChevronRight aria-hidden="true" size={15} className="ml-auto opacity-50" />
        </NavLink>
        <div className="sidebar-note">
          <Building2 aria-hidden="true" size={17} />
          <span>Organization-wide overview</span>
        </div>
        <div className="sidebar-bottom">CEO workspace</div>
      </aside>

      <div className="dashboard-main-column">
        <AppHeader />
        <div className="dashboard-mobile-nav">
          <NavLink to="/ceo" end className={({ isActive }) => `sidebar-link${isActive ? " sidebar-link-active" : ""}`}>
            <BarChart3 aria-hidden="true" size={17} /> Dashboard
          </NavLink>
        </div>
        <main className="dashboard-content"><Outlet /></main>
      </div>
    </div>
  );
}
