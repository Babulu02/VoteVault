import { useState } from "react";
import { Mail, Smartphone } from "lucide-react";
import { useTranslation } from "react-i18next";
import { Alert, Button, Card, Input, OtpInput } from "./ui";

const API_BASE = import.meta.env.VITE_API_BASE_URL || "http://127.0.0.1:8000";

export default function ForgotVoterId() {
  const { t } = useTranslation();
  const [channel, setChannel] = useState<"email" | "sms">("email");
  const [contactValue, setContactValue] = useState("");
  const [otpCode, setOtpCode] = useState("");
  const [otpSent, setOtpSent] = useState(false);
  const [loading, setLoading] = useState(false);
  const [status, setStatus] = useState<{ variant: "info" | "success" | "error"; text: string } | null>(null);

  async function requestRecoveryOtp() {
    setLoading(true);
    setStatus(null);
    try {
      const res = await fetch(`${API_BASE}/api/voter/forgot-id/request`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ contact_channel: channel, contact_value: contactValue.trim() }),
      });
      const data = await res.json();
      if (res.ok) {
        setOtpSent(true);
        setStatus({ variant: "info", text: data.message });
      } else {
        setStatus({ variant: "error", text: data.detail || "Unable to process request" });
      }
    } catch (err) {
      setStatus({ variant: "error", text: err instanceof Error ? err.message : String(err) });
    } finally {
      setLoading(false);
    }
  }

  async function verifyRecoveryOtp() {
    setLoading(true);
    setStatus(null);
    try {
      const res = await fetch(`${API_BASE}/api/voter/forgot-id/verify`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          contact_channel: channel,
          contact_value: contactValue.trim(),
          otp_code: otpCode,
        }),
      });
      const data = await res.json();
      if (res.ok) {
        setStatus({ variant: "success", text: data.message });
      } else {
        setStatus({ variant: "error", text: data.detail || "Verification failed" });
      }
    } catch (err) {
      setStatus({ variant: "error", text: err instanceof Error ? err.message : String(err) });
    } finally {
      setLoading(false);
    }
  }

  return (
    <Card title={t("forgotId.title")} style={{ marginTop: "var(--space-4)" }}>
      <p style={{ marginTop: 0, fontSize: "var(--text-sm)", color: "var(--text-muted)" }}>
        {t("forgotId.desc")}
      </p>

      <div style={{ display: "flex", gap: "var(--space-2)", marginBottom: "var(--space-3)" }}>
        <Button
          size="sm"
          variant={channel === "email" ? "primary" : "secondary"}
          onClick={() => {
            setChannel("email");
            setContactValue("");
          }}
        >
          <Mail size={14} strokeWidth={1.75} />
          <span>{t("register.channelEmail")}</span>
        </Button>
        <Button
          size="sm"
          variant={channel === "sms" ? "primary" : "secondary"}
          onClick={() => {
            setChannel("sms");
            setContactValue("");
          }}
        >
          <Smartphone size={14} strokeWidth={1.75} />
          <span>{t("register.channelSms")}</span>
        </Button>
      </div>

      <div style={{ display: "flex", gap: "var(--space-3)", flexWrap: "wrap", alignItems: "flex-end" }}>
        <div style={{ flex: 1, minWidth: 220 }}>
          <Input
            label={channel === "email" ? t("register.channelEmail") : t("register.channelSms")}
            value={contactValue}
            onChange={(e) => setContactValue(e.target.value)}
            placeholder={channel === "email" ? t("register.emailPlaceholder") : t("register.phonePlaceholder")}
          />
        </div>
        <Button variant="secondary" onClick={requestRecoveryOtp} loading={loading}>
          {t("register.sendOtpBtn")}
        </Button>
      </div>

      {otpSent && (
        <div style={{ marginTop: "var(--space-4)", display: "grid", gap: "var(--space-3)" }}>
          <OtpInput idPrefix="forgot-id-otp" label={t("register.otpLabel")} value={otpCode} onChange={setOtpCode} />
          <div>
            <Button onClick={verifyRecoveryOtp} loading={loading} disabled={otpCode.length !== 6}>
              {t("forgotId.verifyBtn")}
            </Button>
          </div>
        </div>
      )}

      {status && (
        <Alert variant={status.variant} style={{ marginTop: "var(--space-3)" }}>
          {status.text}
        </Alert>
      )}
    </Card>
  );
}
