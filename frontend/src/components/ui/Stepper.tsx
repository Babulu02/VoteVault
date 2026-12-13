import { Check } from "lucide-react";

export interface StepItem {
  id: string;
  label: string;
}

export interface StepperProps {
  steps: StepItem[];
  activeIndex: number;
  onSelectStep?: (index: number) => void;
}

export function Stepper({ steps, activeIndex, onSelectStep }: StepperProps) {
  return (
    <nav aria-label="Voting progress" style={{ marginBottom: "var(--space-6)" }}>
      <ol
        style={{
          listStyle: "none",
          margin: 0,
          padding: 0,
          display: "grid",
          gridTemplateColumns: `repeat(${steps.length}, minmax(0, 1fr))`,
          gap: "var(--space-2)",
        }}
      >
        {steps.map((step, idx) => {
          const isCompleted = idx < activeIndex;
          const isCurrent = idx === activeIndex;
          return (
            <li key={step.id}>
              <button
                type="button"
                aria-current={isCurrent ? "step" : undefined}
                onClick={() => onSelectStep?.(idx)}
                style={{
                  width: "100%",
                  minHeight: 48,
                  display: "flex",
                  alignItems: "center",
                  gap: "var(--space-2)",
                  padding: "var(--space-3)",
                  borderRadius: "var(--radius-card)",
                  border: `1px solid ${
                    isCurrent ? "var(--primary)" : isCompleted ? "var(--success)" : "var(--border)"
                  }`,
                  background: isCurrent
                    ? "var(--primary-soft)"
                    : isCompleted
                    ? "var(--success-soft)"
                    : "var(--surface)",
                  color: "var(--text)",
                  fontWeight: isCurrent ? 700 : 500,
                  fontSize: "var(--text-sm)",
                  cursor: onSelectStep ? "pointer" : "default",
                  textAlign: "left",
                }}
              >
                <span
                  aria-hidden="true"
                  style={{
                    width: 26,
                    height: 26,
                    borderRadius: "var(--radius-pill)",
                    display: "inline-flex",
                    alignItems: "center",
                    justifyContent: "center",
                    flexShrink: 0,
                    fontSize: "var(--text-xs)",
                    fontWeight: 700,
                    background: isCurrent
                      ? "var(--primary)"
                      : isCompleted
                      ? "var(--success)"
                      : "var(--surface-2)",
                    color: isCurrent || isCompleted ? "var(--text-on-primary)" : "var(--text)",
                  }}
                >
                  {isCompleted ? <Check size={14} strokeWidth={1.75} /> : idx + 1}
                </span>
                <span>{step.label}</span>
              </button>
            </li>
          );
        })}
      </ol>
    </nav>
  );
}
