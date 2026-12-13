export function Spinner({ label = "Loading..." }: { label?: string }) {
  return (
    <span role="status" aria-label={label} style={{ display: "inline-flex", alignItems: "center", gap: "var(--space-2)" }}>
      <span className="vv-spinner" aria-hidden="true" />
    </span>
  );
}
