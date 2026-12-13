import { useState } from "react";
import { Check, Copy } from "lucide-react";
import { Button } from "./Button";

function truncateMiddle(val: string, head = 10, tail = 8): string {
  if (val.length <= head + tail + 3) return val;
  return `${val.slice(0, head)}...${val.slice(-tail)}`;
}

export function CopyField({ label, value }: { label: string; value: string }) {
  const [copied, setCopied] = useState(false);

  async function handleCopy() {
    try {
      await navigator.clipboard.writeText(value);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 1800);
    } catch {
      // ignore clipboard errors
    }
  }

  return (
    <div
      style={{
        display: "flex",
        alignItems: "center",
        justifyContent: "space-between",
        gap: "var(--space-2)",
        padding: "var(--space-2) var(--space-3)",
        borderRadius: "var(--radius-control)",
        border: "1px solid var(--border)",
        background: "var(--surface-2)",
        fontSize: "var(--text-sm)",
      }}
    >
      <div style={{ minWidth: 0 }}>
        <span style={{ color: "var(--text-muted)", marginRight: "var(--space-2)", fontWeight: 600 }}>{label}:</span>
        <code title={value} style={{ fontFamily: "var(--font-mono)" }}>
          {truncateMiddle(value)}
        </code>
      </div>
      <Button variant="secondary" size="sm" onClick={handleCopy} aria-label={`Copy ${label}`}>
        {copied ? <Check size={16} strokeWidth={1.75} /> : <Copy size={16} strokeWidth={1.75} />}
      </Button>
    </div>
  );
}
