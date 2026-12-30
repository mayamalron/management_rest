import { type ReactNode, useCallback, useEffect, useState } from "react";
import { he } from "../i18n/he";
import { type Toast, ToastContext } from "./toastContext";

const VISIBLE_MS = 8000;

/** One message at a time, above the phone's tab bar. A new one replaces the last. */
export function ToastProvider({ children }: { children: ReactNode }) {
  const [toast, setToast] = useState<Toast | null>(null);
  const show = useCallback((t: Toast) => setToast({ ...t }), []);

  useEffect(() => {
    if (!toast) return;
    const id = setTimeout(() => setToast(null), VISIBLE_MS);
    return () => clearTimeout(id);
  }, [toast]);

  return (
    <ToastContext value={show}>
      {children}
      <div
        role="status"
        className="pointer-events-none fixed inset-x-4 bottom-20 z-20 flex justify-center md:bottom-6"
      >
        {toast && (
          <div
            className={`pointer-events-auto flex items-center gap-4 rounded-xl px-4 py-3 text-sm text-white shadow-lg ${
              toast.error ? "bg-red-800" : "bg-stone-900"
            }`}
          >
            <span>{toast.text}</span>
            {toast.undo && (
              <button
                type="button"
                className="min-h-8 shrink-0 font-bold underline"
                onClick={() => {
                  setToast(null);
                  toast.undo?.();
                }}
              >
                {he.common.undo}
              </button>
            )}
          </div>
        )}
      </div>
    </ToastContext>
  );
}
