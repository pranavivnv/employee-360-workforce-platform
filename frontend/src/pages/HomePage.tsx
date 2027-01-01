import { ArrowUpRight, Check, Layers3 } from "lucide-react";

import { useDocumentTitle } from "../hooks/useDocumentTitle";

const foundationItems = ["React + TypeScript", "Vite + Tailwind CSS", "Routes + API client"];

export default function HomePage() {
  useDocumentTitle("Home");

  return (
    <section className="relative overflow-hidden rounded-3xl border border-slate-200 bg-white p-7 shadow-sm sm:p-12">
      <div className="pointer-events-none absolute -right-16 -top-24 size-72 rounded-full bg-indigo-100/60 blur-3xl" />
      <div className="relative max-w-2xl">
        <div className="mb-7 inline-flex items-center gap-2 rounded-full border border-slate-200 bg-white px-3 py-1.5 text-xs font-medium text-slate-600 shadow-sm">
          <Layers3 aria-hidden="true" className="size-3.5 text-indigo-600" />
          Frontend foundation · Phase 3B-1
        </div>
        <p className="mb-3 text-sm font-semibold uppercase tracking-[0.16em] text-indigo-700">Workforce operations</p>
        <h1 className="text-4xl font-semibold tracking-tight text-slate-950 sm:text-5xl">
          A clearer view of work, starts here.
        </h1>
        <p className="mt-5 max-w-xl text-base leading-7 text-slate-600">
          The Employee 360° frontend foundation is ready for the next implementation phase.
          This placeholder confirms the application shell, routing, styles, and API client are connected.
        </p>
        <ul className="mt-8 grid gap-3 text-sm text-slate-700 sm:grid-cols-3">
          {foundationItems.map((item) => (
            <li key={item} className="flex items-center gap-2 rounded-xl bg-slate-50 px-3 py-3">
              <Check aria-hidden="true" className="size-4 shrink-0 text-emerald-600" />
              {item}
            </li>
          ))}
        </ul>
        <a
          href="https://react.dev/"
          target="_blank"
          rel="noreferrer"
          className="mt-9 inline-flex items-center gap-2 text-sm font-semibold text-indigo-700 hover:text-indigo-900"
        >
          Explore the frontend stack
          <ArrowUpRight aria-hidden="true" className="size-4" />
        </a>
      </div>
    </section>
  );
}
