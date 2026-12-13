import React from "react";

export interface CardProps extends React.HTMLAttributes<HTMLElement> {
  title?: string;
  headerRight?: React.ReactNode;
}

export function Card({ title, headerRight, children, style, className = "", ...rest }: CardProps) {
  return (
    <section
      className={`vv-card ${className}`}
      style={{
        background: "var(--surface)",
        border: "1px solid var(--border)",
        borderRadius: "var(--radius-card)",
        padding: "var(--space-6)",
        boxShadow: "var(--shadow-card)",
        marginBottom: "var(--space-4)",
        ...style,
      }}
      {...rest}
    >
      {(title || headerRight) && (
        <div
          style={{
            display: "flex",
            flexWrap: "wrap",
            justifyContent: "space-between",
            alignItems: "center",
            gap: "var(--space-2)",
            marginBottom: "var(--space-4)",
          }}
        >
          {title && <h2 style={{ margin: 0, fontSize: "var(--text-lg)", fontWeight: 700 }}>{title}</h2>}
          {headerRight}
        </div>
      )}
      {children}
    </section>
  );
}
