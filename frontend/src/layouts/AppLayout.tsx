import { Outlet, useLocation } from "react-router-dom";

import AppHeader from "../components/AppHeader";

export default function AppLayout() {
  const location = useLocation();
  if (location.pathname.startsWith("/ceo")) return <Outlet />;

  return (
    <div className="min-h-screen bg-slate-50 text-slate-900">
      <AppHeader />
      <main className="mx-auto w-full max-w-6xl px-5 py-10 sm:px-8 sm:py-14">
        <Outlet />
      </main>
      <footer className="mx-auto max-w-6xl px-5 pb-8 text-xs text-slate-400 sm:px-8">
        Employee 360° · Workforce operations foundation
      </footer>
    </div>
  );
}
