import React, { useRef } from "react";

export interface OtpInputProps {
  label: string;
  value: string;
  onChange: (val: string) => void;
  icon?: React.ReactNode;
  length?: number;
  disabled?: boolean;
  idPrefix?: string;
}

export function OtpInput({
  label,
  value,
  onChange,
  icon,
  length = 6,
  disabled = false,
  idPrefix = "otp",
}: OtpInputProps) {
  const inputsRef = useRef<Array<HTMLInputElement | null>>([]);
  const digits = Array.from({ length }, (_, idx) => value[idx] || "");

  function updateAt(idx: number, ch: string) {
    const clean = ch.replace(/\D/g, "");
    if (!clean) {
      const next = digits.map((d, i) => (i === idx ? "" : d)).join("");
      onChange(next);
      return;
    }
    const arr = [...digits];
    for (let offset = 0; offset < clean.length && idx + offset < length; offset++) {
      arr[idx + offset] = clean[offset];
    }
    onChange(arr.join(""));
    const nextFocus = Math.min(length - 1, idx + clean.length);
    inputsRef.current[nextFocus]?.focus();
  }

  function handleKeyDown(idx: number, e: React.KeyboardEvent<HTMLInputElement>) {
    if (e.key === "Backspace" && !digits[idx] && idx > 0) {
      inputsRef.current[idx - 1]?.focus();
    } else if (e.key === "ArrowLeft" && idx > 0) {
      inputsRef.current[idx - 1]?.focus();
    } else if (e.key === "ArrowRight" && idx < length - 1) {
      inputsRef.current[idx + 1]?.focus();
    }
  }

  function handlePaste(e: React.ClipboardEvent<HTMLInputElement>) {
    e.preventDefault();
    const pasted = e.clipboardData.getData("text").replace(/\D/g, "").slice(0, length);
    if (pasted) {
      onChange(pasted);
      inputsRef.current[Math.min(length - 1, pasted.length - 1)]?.focus();
    }
  }

  return (
    <fieldset style={{ border: "none", margin: 0, padding: 0 }}>
      <legend
        style={{
          display: "inline-flex",
          alignItems: "center",
          gap: "var(--space-2)",
          fontSize: "var(--text-sm)",
          fontWeight: 600,
          color: "var(--text)",
          marginBottom: "var(--space-2)",
        }}
      >
        {icon && <span aria-hidden="true" style={{ display: "inline-flex", color: "var(--primary)" }}>{icon}</span>}
        <span>{label}</span>
      </legend>
      <div style={{ display: "flex", gap: "var(--space-2)", flexWrap: "wrap" }}>
        {digits.map((digit, idx) => (
          <input
            key={idx}
            ref={(el) => {
              inputsRef.current[idx] = el;
            }}
            id={`${idPrefix}-${idx}`}
            aria-label={`${label} digit ${idx + 1}`}
            type="text"
            inputMode="numeric"
            autoComplete={idx === 0 ? "one-time-code" : "off"}
            maxLength={1}
            disabled={disabled}
            value={digit}
            onChange={(e) => updateAt(idx, e.target.value)}
            onKeyDown={(e) => handleKeyDown(idx, e)}
            onPaste={handlePaste}
            style={{
              width: 44,
              height: 48,
              textAlign: "center",
              fontSize: "var(--text-lg)",
              fontWeight: 700,
              borderRadius: "var(--radius-control)",
              border: `1px solid ${digit ? "var(--primary)" : "var(--border)"}`,
              background: "var(--surface)",
              color: "var(--text)",
            }}
          />
        ))}
      </div>
    </fieldset>
  );
}
