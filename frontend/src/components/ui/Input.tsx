import React, { useId } from "react";

export interface InputProps extends React.InputHTMLAttributes<HTMLInputElement> {
  label?: string;
  helperText?: string;
  error?: string;
  prefixIcon?: React.ReactNode;
}

export function Input({
  label,
  helperText,
  error,
  prefixIcon,
  id,
  style,
  ...rest
}: InputProps) {
  const autoId = useId();
  const inputId = id || autoId;
  const helperId = helperText ? `${inputId}-help` : undefined;
  const errorId = error ? `${inputId}-err` : undefined;

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: "var(--space-1)", minWidth: 0 }}>
      {label && (
        <label htmlFor={inputId} style={{ fontSize: "var(--text-sm)", fontWeight: 600, color: "var(--text)" }}>
          {label}
        </label>
      )}
      <div
        style={{
          display: "flex",
          alignItems: "center",
          gap: "var(--space-2)",
          minHeight: 44,
          padding: "0 var(--space-3)",
          borderRadius: "var(--radius-control)",
          border: `1px solid ${error ? "var(--danger)" : "var(--border)"}`,
          background: "var(--surface)",
        }}
      >
        {prefixIcon && (
          <span aria-hidden="true" style={{ color: "var(--text-muted)", display: "inline-flex", flexShrink: 0 }}>
            {prefixIcon}
          </span>
        )}
        <input
          id={inputId}
          aria-invalid={Boolean(error)}
          aria-describedby={[helperId, errorId].filter(Boolean).join(" ") || undefined}
          style={{
            flex: 1,
            minWidth: 0,
            border: "none",
            outline: "none",
            background: "transparent",
            color: "var(--text)",
            fontSize: "var(--text-base)",
            padding: "var(--space-2) 0",
            ...style,
          }}
          {...rest}
        />
      </div>
      {helperText && !error && (
        <span id={helperId} style={{ fontSize: "var(--text-xs)", color: "var(--text-muted)" }}>
          {helperText}
        </span>
      )}
      {error && (
        <span id={errorId} role="alert" style={{ fontSize: "var(--text-xs)", color: "var(--danger)", fontWeight: 600 }}>
          {error}
        </span>
      )}
    </div>
  );
}
