import { useAuth } from "../auth/AuthContext";
import { useDocumentTitle } from "../hooks/useDocumentTitle";

export default function RoleHomePage({ role }: { role: string }) {
  const { user } = useAuth();
  useDocumentTitle(`${role} access`);

  return (
    <section className="rounded-3xl border border-slate-200 bg-white p-8 shadow-sm sm:p-12">
      <p className="text-sm font-semibold uppercase tracking-[0.16em] text-indigo-700">{role} access</p>
      <h1 className="mt-3 text-3xl font-semibold tracking-tight text-slate-950">You’re signed in.</h1>
      <p className="mt-4 max-w-xl text-base leading-7 text-slate-600">
        Authentication is connected for {user?.email ?? "your account"}. Role-specific workspace pages will be added in a later phase.
      </p>
    </section>
  );
}
