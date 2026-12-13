import React from "react";
import { AlertCircle, AlertTriangle, CheckCircle2, Info } from "lucide-react";

type AlertVariant = "info" | "success" | "warning" | "error";

export interface AlertProps {
  variant?: AlertVariant;
  children: React.ReactNode;
  style?: React.CSSProperties;
}

const ALERT_MAP: Record<AlertVariant, { bg: string; border: string; text: string; Icon: typeof Info }> = {
  info: { bg: "var(--info-soft)", border: "var(--info)", text: "var(--info)", Icon: Info },
  success: { bg: "var(--success-soft)", border: "var(--success)", text: "var(--success)", Icon: CheckCircle2 },
  warning: { bg: "var(--warning-soft)", border: "var(--warning)", text: "var(--warning)", Icon: AlertTriangle },
  error: { bg: "var(--danger-soft)", border: "var(--danger)", text: "var(--danger)", Icon: AlertCircle },
};

export function Alert({ variant = "info", children, style }: AlertProps) {
  const { bg, border, text, Icon } = ALERT_MAP[variant];
  return (
    <div
      role={variant === "error" || variant === "warning" ? "alert" : "status"}
      style={{
        display: "flex",
        alignItems: "flex-start",
        gap: "var(--space-2)",
        padding: "var(--space-3) var(--space-4)",
        borderRadius: "var(--radius-control)",
        border: `1px solid ${border}`,
        background: bg,
        color: text,
        fontSize: "var(--text-sm)",
        fontWeight: 500,
        ...style,
      }}
    >
      <Icon size={18} strokeWidth={1.75} style={{ flexShrink: 0, marginTop: 2 }} aria-hidden="true" />
      <div style={{ flex: 1, minWidth: 0, overflowWrap: "anywhere", wordBreak: "break-word" }}>{children}</div>
    </div>
  );
}
