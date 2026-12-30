import { type InputHTMLAttributes, type ReactNode, type TextareaHTMLAttributes, useId } from "react";
import { he } from "../i18n/he";

const inputClass =
  "w-full rounded-lg border border-stone-300 bg-white px-3 py-2.5 text-base outline-none focus:border-brand-600 focus:ring-2 focus:ring-brand-100";

const warnClass = "border-amber-500! bg-amber-50!";

interface FieldProps {
  label: string;
  hint?: string;
  error?: string;
  /** Marks the field as worth checking. */
  warn?: string;
}

/** The error sits outside the label, so it doesn't become part of the field's name. */
function Field({
  label,
  hint,
  error,
  warn,
  errorId,
  children,
}: FieldProps & { errorId?: string; children: ReactNode }) {
  return (
    <div>
      <label className="block">
        <span className="mb-1 block text-sm font-medium text-stone-700">
          {label}
          {hint && <span className="font-normal text-stone-500"> ({hint})</span>}
          {warn && <span className="font-normal text-amber-800"> · {warn}</span>}
        </span>
        {children}
      </label>
      {error && (
        <p id={errorId} role="alert" className="mt-1 text-sm text-red-700">
          {error}
        </p>
      )}
    </div>
  );
}

type InputProps = FieldProps &
  Omit<InputHTMLAttributes<HTMLInputElement>, "onChange"> & { onChange: (v: string) => void };

export function TextField({ label, hint, error, warn, onChange, className, ...rest }: InputProps) {
  const errorId = useId();
  return (
    <Field label={label} hint={hint} error={error} warn={warn} errorId={errorId}>
      <input
        {...rest}
        aria-invalid={error ? true : undefined}
        aria-describedby={error ? errorId : undefined}
        onChange={(e) => onChange(e.target.value)}
        className={`${inputClass} ${warn ? warnClass : ""} ${className ?? ""}`}
      />
    </Field>
  );
}

type AreaProps = FieldProps &
  Omit<TextareaHTMLAttributes<HTMLTextAreaElement>, "onChange"> & { onChange: (v: string) => void };

export function TextArea({ label, hint, error, onChange, ...rest }: AreaProps) {
  return (
    <Field label={label} hint={hint} error={error}>
      <textarea
        rows={3}
        {...rest}
        onChange={(e) => onChange(e.target.value)}
        className={inputClass}
      />
    </Field>
  );
}

export function SelectField<T extends string>({
  label,
  value,
  options,
  onChange,
  error,
  warn,
}: FieldProps & {
  value: T;
  options: { value: T; label: string }[];
  onChange: (v: T) => void;
}) {
  return (
    <Field label={label} error={error} warn={warn}>
      <select
        value={value}
        onChange={(e) => onChange(e.target.value as T)}
        className={`${inputClass} ${warn ? warnClass : ""}`}
      >
        {options.map((o) => (
          <option key={o.value} value={o.value}>
            {o.label}
          </option>
        ))}
      </select>
    </Field>
  );
}

export function FormActions({ saving, onCancel }: { saving: boolean; onCancel: () => void }) {
  return (
    <div className="flex gap-3">
      <button
        type="submit"
        disabled={saving}
        className="flex-1 rounded-lg bg-brand-800 px-6 py-3 font-medium text-white hover:bg-brand-700 disabled:opacity-60 sm:flex-none"
      >
        {saving ? he.common.saving : he.common.save}
      </button>
      <button
        type="button"
        onClick={onCancel}
        className="rounded-lg border border-stone-300 bg-white px-6 py-3 text-stone-700 hover:bg-stone-100"
      >
        {he.common.cancel}
      </button>
    </div>
  );
}

export function FormError({ children }: { children: ReactNode }) {
  return (
    <p role="alert" className="rounded-lg bg-red-50 px-3 py-2 text-sm text-red-700">
      {children}
    </p>
  );
}

export function LoadState({ isError, onRetry }: { isError: boolean; onRetry: () => void }) {
  if (!isError) return <p className="text-stone-500">{he.common.loading}</p>;
  return (
    <p className="text-red-700">
      {he.common.error}{" "}
      <button type="button" className="underline" onClick={onRetry}>
        {he.common.retry}
      </button>
    </p>
  );
}
