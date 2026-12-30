import { Link } from "react-router";
import { he } from "../i18n/he";

export function PlaceholderPage({ title, phase }: { title: string; phase: number }) {
  return (
    <div className="mx-auto max-w-4xl">
      <h1 className="mb-4 text-2xl font-bold text-brand-900">{title}</h1>
      <div className="rounded-2xl border border-dashed border-stone-300 bg-white p-8 text-center">
        <div className="mb-1 font-medium text-stone-700">{he.common.comingSoon}</div>
        <p className="text-stone-500">{he.common.comingSoonBody(phase)}</p>
      </div>
    </div>
  );
}

export function NotFoundPage() {
  return (
    <div className="mx-auto max-w-4xl text-center">
      <h1 className="mb-4 text-2xl font-bold text-brand-900">{he.common.notFound}</h1>
      <Link to="/wines" className="text-brand-700 underline">
        {he.common.backHome}
      </Link>
    </div>
  );
}
