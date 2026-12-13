import React from "react";

type BadgeVariant = "neutral" | "success" | "warning" | "danger" | "info";

export interface BadgeProps {
  variant?: BadgeVariant;
  icon?: React.ReactNode;
  children: React.ReactNode;
}

const BADGE_STYLES: Record<BadgeVariant, React.CSSProperties> = {
  neutral: { background: "var(--surface-2)", color: "var(--text)", borderColor: "var(--border)" },
  success: { background: "var(--success-soft)", color: "var(--success)", borderColor: "var(--success)" },
  warning: { background: "var(--warning-soft)", color: "var(--warning)", borderColor: "var(--warning)" },
  danger: { background: "var(--danger-soft)", color: "var(--danger)", borderColor: "var(--danger)" },
  info: { background: "var(--info-soft)", color: "var(--info)", borderColor: "var(--info)" },
};

export function Badge({ variant = "neutral", icon, children }: BadgeProps) {
  return (
    <span
      style={{
        display: "inline-flex",
        alignItems: "center",
        gap: "var(--space-1)",
        padding: "0.2rem 0.6rem",
        borderRadius: "var(--radius-pill)",
        fontSize: "var(--text-xs)",
        fontWeight: 600,
        border: "1px solid",
        ...BADGE_STYLES[variant],
      }}
    >
      {icon && <span aria-hidden="true" style={{ display: "inline-flex" }}>{icon}</span>}
      {children}
    </span>
  );
}
