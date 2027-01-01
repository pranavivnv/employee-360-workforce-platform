import { Link } from "react-router-dom";

import { useDocumentTitle } from "../hooks/useDocumentTitle";

export default function NotFoundPage() {
  useDocumentTitle("Page not found");

  return (
    <section className="rounded-3xl border border-slate-200 bg-white px-7 py-14 text-center shadow-sm sm:py-20">
      <p className="text-sm font-semibold uppercase tracking-[0.16em] text-indigo-700">404 · Not found</p>
      <h1 className="mt-3 text-3xl font-semibold tracking-tight text-slate-950">That page isn’t here.</h1>
      <p className="mx-auto mt-3 max-w-md text-sm leading-6 text-slate-600">
        The address may have changed, or the page may not be part of this foundation yet.
      </p>
      <Link
        to="/"
        className="mt-7 inline-flex rounded-lg bg-indigo-700 px-4 py-2.5 text-sm font-semibold text-white transition hover:bg-indigo-800 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-indigo-700"
      >
        Return home
      </Link>
    </section>
  );
}
