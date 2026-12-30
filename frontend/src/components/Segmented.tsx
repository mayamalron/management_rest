/** A row of buttons, one of them chosen. */
export function Segmented<T extends string | number>({
  label,
  value,
  options,
  onChange,
}: {
  label: string;
  value: T;
  options: { value: T; label: string }[];
  onChange: (value: T) => void;
}) {
  return (
    <div role="radiogroup" aria-label={label} className="flex gap-1 rounded-lg bg-stone-100 p-1">
      {options.map((o) => (
        <button
          key={o.value}
          type="button"
          role="radio"
          aria-checked={o.value === value}
          onClick={() => onChange(o.value)}
          className={`min-h-10 flex-1 rounded-md px-3 text-sm whitespace-nowrap ${
            o.value === value ? "bg-white font-medium text-brand-800 shadow-sm" : "text-stone-600"
          }`}
        >
          {o.label}
        </button>
      ))}
    </div>
  );
}
