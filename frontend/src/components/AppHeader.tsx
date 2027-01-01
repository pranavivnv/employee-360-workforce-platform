import { LogOut } from "lucide-react";
import { Link } from "react-router-dom";

import { useAuth } from "../auth/AuthContext";
import brandMark from "../assets/brand-mark.svg";

export default function AppHeader() {
  const { user, logout } = useAuth();

  return (
    <header className="border-b border-slate-200/80 bg-white">
      <div className="mx-auto flex h-16 max-w-6xl items-center justify-between px-5 sm:px-8">
        <Link to="/" className="flex items-center gap-3 rounded-md focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-indigo-600">
          <img src={brandMark} alt="" className="size-9" />
          <span className="text-sm font-semibold tracking-tight text-slate-900">Employee 360°</span>
        </Link>
        {user && (
          <div className="flex items-center gap-3">
            <span className="hidden text-right sm:block">
              <span className="block text-xs font-medium text-slate-800">{user.email ?? "Signed in"}</span>
              <span className="block text-[11px] text-slate-500">{user.role_names.join(" · ")}</span>
            </span>
            <button className="header-logout" type="button" onClick={logout}>
              <LogOut aria-hidden="true" size={15} />
              <span>Sign out</span>
            </button>
          </div>
        )}
      </div>
    </header>
  );
}
