import { useEffect, useRef, useState } from "react";
import { MessageCircle, Send, X } from "lucide-react";
import { useTranslation } from "react-i18next";
import { Link } from "react-router-dom";
import { Alert, Button, Input, Spinner } from "./ui";

const API_BASE = import.meta.env.VITE_API_BASE_URL || "http://127.0.0.1:8000";
const PANEL_ID = "vv-help-chat-panel";

interface ChatMessage {
  role: "user" | "bot";
  text: string;
  citations?: string[];
  refused?: boolean;
}

export default function ChatWidget({ embedded = false }: { embedded?: boolean }) {
  const { t, i18n } = useTranslation();
  const [open, setOpen] = useState(embedded);
  const [input, setInput] = useState("");
  const [loading, setLoading] = useState(false);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [hasUnread, setHasUnread] = useState(false);
  const launcherRef = useRef<HTMLButtonElement | null>(null);
  const openRef = useRef(open);
  openRef.current = open;

  useEffect(() => {
    if (open) {
      setHasUnread(false);
    }
  }, [open]);

  useEffect(() => {
    if (!open || embedded) return;
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        e.preventDefault();
        setOpen(false);
        launcherRef.current?.focus();
      }
    };
    document.addEventListener("keydown", onKeyDown);
    return () => document.removeEventListener("keydown", onKeyDown);
  }, [open, embedded]);

  async function sendMessage() {
    const trimmed = input.trim();
    if (!trimmed || loading) return;
    setMessages((prev) => [...prev, { role: "user", text: trimmed }]);
    setInput("");
    setLoading(true);
    try {
      const res = await fetch(`${API_BASE}/chat`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ message: trimmed, language: i18n.language }),
      });
      const data = await res.json();
      setMessages((prev) => [
        ...prev,
        {
          role: "bot",
          text: data.answer || t("errorPrefix", { message: data.detail || "Error" }),
          citations: data.citations,
          refused: data.refused,
        },
      ]);
      if (!openRef.current && !embedded) {
        setHasUnread(true);
      }
    } catch (err) {
      setMessages((prev) => [
        ...prev,
        { role: "bot", text: t("errorPrefix", { message: String(err) }), refused: true },
      ]);
      if (!openRef.current && !embedded) {
        setHasUnread(true);
      }
    } finally {
      setLoading(false);
    }
  }

  const launcherLabel = open ? t("chat.close") : t("chat.open");

  return (
    <>
      {!embedded && (
        <div className="vv-chat-launcher-wrap">
          <button
            ref={launcherRef}
            type="button"
            className="vv-chat-launcher"
            onClick={() => setOpen((prev) => !prev)}
            aria-label={launcherLabel}
            aria-expanded={open}
            aria-controls={PANEL_ID}
            title={launcherLabel}
          >
            {open ? (
              <X size={24} strokeWidth={1.75} aria-hidden="true" />
            ) : (
              <MessageCircle size={24} strokeWidth={1.75} aria-hidden="true" />
            )}
            {hasUnread && !open && <span className="vv-chat-unread-dot" aria-hidden="true" />}
          </button>
          <span className="vv-chat-tooltip" aria-hidden="true">
            {launcherLabel}
          </span>
          <span className="vv-sr-only" aria-live="polite">
            {hasUnread && !open ? t("chat.unread") : ""}
          </span>
        </div>
      )}

      {(open || embedded) && (
        <aside
          id={PANEL_ID}
          aria-label={t("chatTitle")}
          className={embedded ? "vv-chat-panel--embedded" : "vv-chat-panel"}
        >
          <div
            style={{
              padding: "var(--space-3) var(--space-4)",
              borderBottom: "1px solid var(--border)",
              background: "var(--surface-2)",
              display: "flex",
              justifyContent: "space-between",
              alignItems: "center",
            }}
          >
            <strong style={{ fontSize: "var(--text-base)" }}>{t("chatTitle")}</strong>
            {!embedded && (
              <Button
                variant="ghost"
                size="sm"
                onClick={() => {
                  setOpen(false);
                  launcherRef.current?.focus();
                }}
                aria-label={t("chat.close")}
              >
                <X size={18} strokeWidth={1.75} aria-hidden="true" />
              </Button>
            )}
          </div>

          <div style={{ padding: "var(--space-2) var(--space-4)", borderBottom: "1px solid var(--border)" }}>
            <Alert variant="info">{t("chatScopeNote")}</Alert>
          </div>

          <div style={{ flex: 1, overflowY: "auto", padding: "var(--space-4)", display: "flex", flexDirection: "column", gap: "var(--space-3)" }}>
            {messages.length === 0 && (
              <p style={{ color: "var(--text-muted)", fontSize: "var(--text-sm)", margin: 0 }}>{t("chatWelcome")}</p>
            )}
            {messages.map((m, idx) => (
              <div key={idx} style={{ alignSelf: m.role === "user" ? "flex-end" : "flex-start", maxWidth: "88%" }}>
                <div
                  style={{
                    padding: "var(--space-3)",
                    borderRadius: "var(--radius-card)",
                    fontSize: "var(--text-sm)",
                    background: m.role === "user" ? "var(--primary-soft)" : m.refused ? "var(--danger-soft)" : "var(--surface-2)",
                    border: `1px solid ${m.refused ? "var(--danger)" : "var(--border)"}`,
                    color: "var(--text)",
                  }}
                >
                  <div>{m.text}</div>
                  {m.citations && m.citations.length > 0 && (
                    <div style={{ marginTop: "var(--space-2)", fontSize: "var(--text-xs)", display: "flex", gap: "var(--space-2)", flexWrap: "wrap" }}>
                      {m.citations.map((c) => (
                        <Link key={c} to="/help" style={{ color: "var(--primary)", fontWeight: 600 }}>
                          [{c}]
                        </Link>
                      ))}
                    </div>
                  )}
                </div>
              </div>
            ))}
            {loading && (
              <div style={{ alignSelf: "flex-start" }}>
                <Spinner label="Thinking..." />
              </div>
            )}
          </div>

          <div style={{ padding: "var(--space-3) var(--space-4)", borderTop: "1px solid var(--border)", display: "flex", gap: "var(--space-2)", alignItems: "center" }}>
            <div style={{ flex: 1 }}>
              <Input
                aria-label={t("chatPlaceholder")}
                value={input}
                onChange={(e) => setInput(e.target.value)}
                onKeyDown={(e) => e.key === "Enter" && sendMessage()}
                placeholder={t("chatPlaceholder")}
              />
            </div>
            <Button onClick={sendMessage} disabled={loading} aria-label={t("chatSend")}>
              <Send size={16} strokeWidth={1.75} aria-hidden="true" />
            </Button>
          </div>
        </aside>
      )}
    </>
  );
}
