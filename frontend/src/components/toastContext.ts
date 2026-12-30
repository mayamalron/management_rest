import { createContext, useContext } from "react";

export interface Toast {
  text: string;
  error?: boolean;
  /** Shows an undo button. */
  undo?: () => void;
}

export const ToastContext = createContext<(t: Toast) => void>(() => {});
export const useToast = () => useContext(ToastContext);
