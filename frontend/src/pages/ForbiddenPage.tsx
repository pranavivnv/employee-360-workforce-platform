import { Link } from "react-router-dom";

import { useAuth } from "../auth/AuthContext";
import { useDocumentTitle } from "../hooks/useDocumentTitle";

export default function ForbiddenPage() {
  useDocumentTitle("Access denied");
  const { user } = useAuth();

  return (
    <section className="rounded-3xl border border-slate-200 bg-white px-7 py-14 text-center shadow-sm sm:py-20">
      <p className="text-sm font-semibold uppercase tracking-[0.16em] text-amber-700">403 · Access denied</p>
      <h1 className="mt-3 text-3xl font-semibold tracking-tight text-slate-950">This area isn’t available to your account.</h1>
      <p className="mx-auto mt-3 max-w-md text-sm leading-6 text-slate-600">
        {user ? "Your signed-in account does not have a supported workspace role for this area." : "Please sign in to continue."}
      </p>
      <Link to={user ? "/" : "/login"} className="mt-7 inline-flex rounded-lg bg-indigo-700 px-4 py-2.5 text-sm font-semibold text-white hover:bg-indigo-800">
        {user ? "Return to your workspace" : "Go to sign in"}
      </Link>
    </section>
  );
}
