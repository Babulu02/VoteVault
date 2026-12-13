import React from "react";
import { Alert } from "./Alert";

export interface ToastItem {
  id: string;
  variant: "info" | "success" | "warning" | "error";
  text: string;
}

export function ToastStack({ items }: { items: ToastItem[] }) {
  if (items.length === 0) return null;
  return (
    <div className="vv-toast-stack" aria-live="polite">
      {items.map((item) => (
        <Alert key={item.id} variant={item.variant}>
          {item.text}
        </Alert>
      ))}
    </div>
  );
}

export function Skeleton({ height = 20, width = "100%" }: { height?: number; width?: string | number }) {
  return (
    <div
      aria-hidden="true"
      style={{
        height,
        width,
        borderRadius: "var(--radius-control)",
        background: "var(--surface-2)",
        border: "1px solid var(--border)",
      }}
    />
  );
}

export function EmptyState({
  icon,
  title,
  description,
}: {
  icon?: React.ReactNode;
  title: string;
  description?: string;
}) {
  return (
    <div
      style={{
        padding: "var(--space-8) var(--space-4)",
        textAlign: "center",
        color: "var(--text-muted)",
        border: "1px dashed var(--border)",
        borderRadius: "var(--radius-card)",
      }}
    >
      {icon && <div style={{ marginBottom: "var(--space-2)", display: "inline-flex" }}>{icon}</div>}
      <div style={{ fontWeight: 600, color: "var(--text)", marginBottom: "var(--space-1)" }}>{title}</div>
      {description && <div style={{ fontSize: "var(--text-sm)" }}>{description}</div>}
    </div>
  );
}
