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
  type = "text",
  inputMode = "decimal",
}: {
  label: string;
  value: string;
  onChange: (v: string) => void;
  error: string | null;
  submitted: boolean;
  hint?: string;
  placeholder?: string;
  type?: "text" | "date" | "url";
  inputMode?: "decimal" | "numeric" | "text" | "url";
}) {
  const id = useId();
  const [touched, setTouched] = useState(false);
  const show = ((touched && value !== "") || submitted) && error !== null;
  const describedBy = [show ? `${id}-err` : null, hint ? `${id}-hint` : null].filter(Boolean).join(" ");
  return (
    <div className="field">
      <label htmlFor={id}>{label}</label>
      <input
        id={id}
        type={type}
        inputMode={type === "date" ? undefined : inputMode}
        value={value}
        placeholder={placeholder}
        autoComplete="off"
        aria-invalid={show}
        aria-describedby={describedBy || undefined}
        onChange={(e) => onChange(e.target.value)}
        onBlur={() => setTouched(true)}
      />
      {hint && (
        <p id={`${id}-hint`} className="muted small">
          {hint}
        </p>
      )}
      {show && (
        <p id={`${id}-err`} className="field-error">
          {error}
        </p>
      )}
    </div>
  );
}
