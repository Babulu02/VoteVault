import React, { useId } from "react";

export interface SelectOption {
  value: string;
  label: string;
}

export interface SelectProps extends React.SelectHTMLAttributes<HTMLSelectElement> {
  label?: string;
  helperText?: string;
  error?: string;
  options: SelectOption[];
}

export function Select({ label, helperText, error, options, id, style, ...rest }: SelectProps) {
  const autoId = useId();
  const selectId = id || autoId;

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: "var(--space-1)", minWidth: 0 }}>
      {label && (
        <label htmlFor={selectId} style={{ fontSize: "var(--text-sm)", fontWeight: 600, color: "var(--text)" }}>
          {label}
        </label>
      )}
      <select
        id={selectId}
        aria-invalid={Boolean(error)}
        style={{
          minHeight: 44,
          padding: "var(--space-2) var(--space-3)",
          borderRadius: "var(--radius-control)",
          border: `1px solid ${error ? "var(--danger)" : "var(--border)"}`,
          background: "var(--surface)",
          color: "var(--text)",
          fontSize: "var(--text-base)",
          ...style,
        }}
        {...rest}
      >
        {options.map((o) => (
          <option key={o.value} value={o.value}>
            {o.label}
          </option>
        ))}
      </select>
      {helperText && !error && (
        <span style={{ fontSize: "var(--text-xs)", color: "var(--text-muted)" }}>{helperText}</span>
      )}
      {error && (
        <span role="alert" style={{ fontSize: "var(--text-xs)", color: "var(--danger)", fontWeight: 600 }}>
          {error}
        </span>
      )}
    </div>
  );
}
