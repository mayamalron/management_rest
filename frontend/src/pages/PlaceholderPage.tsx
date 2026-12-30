import { Link } from "react-router";
import { he } from "../i18n/he";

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
