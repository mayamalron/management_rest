import { type FormEvent, useState } from "react";
import { Navigate, useLocation, useNavigate } from "react-router";
import { ApiError } from "../api/client";
import { useLogin, useMe } from "../api/hooks";
import { GlassIcon } from "../components/icons";
import { he } from "../i18n/he";

export function LoginPage() {
  const { data: me } = useMe();
  const login = useLogin();
  const navigate = useNavigate();
  const location = useLocation();
  const from = (location.state as { from?: string } | null)?.from ?? "/wines";
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");

  if (me) return <Navigate to={from} replace />;

  function onSubmit(e: FormEvent) {
    e.preventDefault();
    login.mutate({ email, password }, { onSuccess: () => navigate(from, { replace: true }) });
  }

  const error = login.error
    ? login.error instanceof ApiError && login.error.status === 401
      ? he.auth.invalid
      : login.error instanceof ApiError && login.error.status === 429
        ? he.auth.tooMany
        : he.auth.genericError
    : null;

  return (
    <div className="grid min-h-dvh place-items-center bg-brand-50 px-4">
      <form
        onSubmit={onSubmit}
        className="w-full max-w-sm rounded-2xl bg-white p-6 shadow-sm ring-1 ring-brand-100"
      >
        <div className="mb-6 flex flex-col items-center gap-2 text-center">
          <GlassIcon className="size-10 text-brand-700" />
          <h1 className="text-xl font-bold text-brand-900">{he.appName}</h1>
          <p className="text-sm text-stone-500">{he.auth.title}</p>
        </div>

        <label className="mb-4 block">
          <span className="mb-1 block text-sm font-medium text-stone-700">{he.auth.email}</span>
          <input
            type="email"
            dir="ltr"
            autoComplete="username"
            required
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            className="w-full rounded-lg border border-stone-300 px-3 py-2.5 text-start text-base outline-none focus:border-brand-600 focus:ring-2 focus:ring-brand-100"
          />
        </label>
        <label className="mb-5 block">
          <span className="mb-1 block text-sm font-medium text-stone-700">{he.auth.password}</span>
          <input
            type="password"
            dir="ltr"
            autoComplete="current-password"
            required
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            className="w-full rounded-lg border border-stone-300 px-3 py-2.5 text-start text-base outline-none focus:border-brand-600 focus:ring-2 focus:ring-brand-100"
          />
        </label>

        {error && (
          <p role="alert" className="mb-4 rounded-lg bg-red-50 px-3 py-2 text-sm text-red-700">
            {error}
          </p>
        )}

        <button
          type="submit"
          disabled={login.isPending}
          className="w-full rounded-lg bg-brand-800 py-3 font-medium text-white transition-colors hover:bg-brand-700 disabled:opacity-60"
        >
          {login.isPending ? he.auth.submitting : he.auth.submit}
        </button>
      </form>
    </div>
  );
}
