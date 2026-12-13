import { useEffect, useState } from "react";
import { Mail, Smartphone } from "lucide-react";
import { useTranslation } from "react-i18next";
import { useSession } from "../context/SessionContext";
import { Alert, Badge, Button, Card, Input, OtpInput } from "./ui";

const API_BASE = import.meta.env.VITE_API_BASE_URL || "http://127.0.0.1:8000";

export interface OtpVerificationProps {
  initialVoterId?: string;
  initialFallback?: boolean;
  onContinue?: () => void;
}

export default function OtpVerification({
  initialVoterId = "voter-001",
  initialFallback = false,
  onContinue,
}: OtpVerificationProps) {
  const { t, i18n } = useTranslation();
  const { setAuthenticatedUser } = useSession();
  const [voterId, setVoterId] = useState(initialVoterId);
  const [fallback, setFallback] = useState(initialFallback);
  const [emailCode, setEmailCode] = useState("");
  const [smsCode, setSmsCode] = useState("");
  const [cooldown, setCooldown] = useState(0);
  const [loadingReq, setLoadingReq] = useState(false);
  const [loadingVer, setLoadingVer] = useState(false);
  const [status, setStatus] = useState<{ variant: "info" | "success" | "error"; text: string } | null>(null);
  const [authenticated, setAuthenticated] = useState(false);

  useEffect(() => {
    if (cooldown <= 0) return;
    const id = window.setTimeout(() => setCooldown((c) => c - 1), 1000);
    return () => window.clearTimeout(id);
  }, [cooldown]);

  async function requestOtp() {
    setLoadingReq(true);
    try {
      const res = await fetch(`${API_BASE}/api/auth/otp/request`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ voter_id: voterId, fallback, language: i18n.language }),
      });
      const data = await res.json();
      if (res.ok) {
        setCooldown(30);
        setStatus({
          variant: "info",
          text: t("otpSentMsg", { channels: data.channels.join(" & "), language: data.language }),
        });
      } else {
        setStatus({ variant: "error", text: t("errorPrefix", { message: data.detail }) });
      }
    } finally {
      setLoadingReq(false);
    }
  }

  async function verifyOtp() {
    setLoadingVer(true);
    try {
      const res = await fetch(`${API_BASE}/api/auth/otp/verify`, {
        method: "POST",
        credentials: "include",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ voter_id: voterId, email_code: emailCode, sms_code: smsCode }),
      });
      const data = await res.json();
      if (data.authenticated) {
        setAuthenticatedUser({ authenticated: true, role: "voter", sub: voterId }, data.access_token);
        setAuthenticated(true);
        setStatus({ variant: "success", text: t("otpAuthSuccess", { mode: data.auth_mode }) });
      } else {
        setStatus({ variant: "error", text: t("otpAuthFailed", { reason: data.reason }) });
      }
    } finally {
      setLoadingVer(false);
    }
  }

  return (
    <Card
      title={t("otpTitle")}
      headerRight={fallback ? <Badge variant="warning">{t("fallbackBadge")}</Badge> : undefined}
    >
      <div style={{ display: "flex", gap: "var(--space-3)", flexWrap: "wrap", alignItems: "flex-end" }}>
        <div style={{ flex: 1, minWidth: 200 }}>
          <Input label={t("voterIdLabel")} value={voterId} onChange={(e) => setVoterId(e.target.value)} />
        </div>
        <label style={{ display: "inline-flex", alignItems: "center", gap: "var(--space-2)", fontSize: "var(--text-sm)", minHeight: 44 }}>
          <input type="checkbox" checked={fallback} onChange={(e) => setFallback(e.target.checked)} />
          <span>{t("otpFallbackLabel")}</span>
        </label>
        <Button variant="secondary" onClick={requestOtp} loading={loadingReq} disabled={cooldown > 0}>
          {cooldown > 0 ? `${t("resendIn")} ${cooldown}s` : t("requestOtp")}
        </Button>
      </div>

      <div style={{ display: "grid", gap: "var(--space-4)", marginTop: "var(--space-6)" }}>
        <OtpInput
          idPrefix="email-otp"
          label={t("emailOtpPlaceholder")}
          icon={<Mail size={16} strokeWidth={1.75} />}
          value={emailCode}
          onChange={setEmailCode}
        />
        <OtpInput
          idPrefix="sms-otp"
          label={t("smsOtpPlaceholder")}
          icon={<Smartphone size={16} strokeWidth={1.75} />}
          value={smsCode}
          onChange={setSmsCode}
        />
      </div>

      <div style={{ display: "flex", gap: "var(--space-3)", flexWrap: "wrap", marginTop: "var(--space-6)" }}>
        <Button onClick={verifyOtp} loading={loadingVer}>
          {t("verifyOtp")}
        </Button>
        {authenticated && onContinue && (
          <Button variant="secondary" onClick={onContinue}>
            {t("continueBtn")}
          </Button>
        )}
      </div>

      {status && (
        <div aria-live="polite" style={{ marginTop: "var(--space-4)" }}>
          <Alert variant={status.variant}>{status.text}</Alert>
        </div>
      )}
    </Card>
  );
}
