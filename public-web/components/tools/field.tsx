"use client";

import { useId, useState } from "react";

/** Text field; shows its error only after blur or when the parent says the form was submitted. */
export function Field({
  label,
  value,
  onChange,
  error,
  submitted,
  hint,
  placeholder,
  inputMode = "decimal",
}: {
  label: string;
  value: string;
  onChange: (v: string) => void;
  error: string | null;
  submitted: boolean;
  hint?: string;
  placeholder?: string;
  inputMode?: "decimal" | "numeric" | "text";
}) {
  const id = useId();
  const [touched, setTouched] = useState(false);
  const show = (touched || submitted) && error !== null;
  const describedBy = [show ? `${id}-err` : null, hint ? `${id}-hint` : null].filter(Boolean).join(" ");
  return (
    <div>
      <label htmlFor={id} className="text-sm text-muted">
        {label}
      </label>
      <input
        id={id}
        type="text"
        inputMode={inputMode}
        value={value}
        placeholder={placeholder}
        aria-invalid={show}
        aria-describedby={describedBy || undefined}
        onChange={(e) => onChange(e.target.value)}
        onBlur={() => setTouched(true)}
        className="mt-1 block min-h-11 w-full rounded border border-rule bg-surface px-3 text-base"
      />
      {hint && (
        <p id={`${id}-hint`} className="text-sm text-muted">
          {hint}
        </p>
      )}
      {show && (
        <p id={`${id}-err`} className="text-sm text-danger">
          {error}
        </p>
      )}
    </div>
  );
}
