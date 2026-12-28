import type { ReactNode } from "react";
import { Navigate, useLocation } from "react-router";
import { useMe } from "../api/hooks";
import { he } from "../i18n/he";

export function RequireAuth({ children }: { children: ReactNode }) {
  const { data: me, isPending } = useMe();
  const location = useLocation();
  if (isPending) return <FullPageMessage>{he.common.loading}</FullPageMessage>;
  if (!me) return <Navigate to="/login" replace state={{ from: location.pathname }} />;
  return children;
}

export function FullPageMessage({ children }: { children: ReactNode }) {
  return <div className="grid min-h-dvh place-items-center text-stone-500">{children}</div>;
}
