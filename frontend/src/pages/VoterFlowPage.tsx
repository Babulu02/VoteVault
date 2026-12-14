import { useEffect, useState } from "react";
import { Lock, Mail, User } from "lucide-react";
import { useTranslation } from "react-i18next";
import { useNavigate } from "react-router-dom";
import ForgotVoterId from "../components/ForgotVoterId";
import { Alert, Button, Card, Input, OtpInput, Stepper } from "../components/ui";
import { useSession } from "../context/SessionContext";

const API_BASE = import.meta.env.VITE_API_BASE_URL || "http://127.0.0.1:8000";

export default function VoterFlowPage() {
  const { t, i18n } = useTranslation();
  const navigate = useNavigate();
  const { setAuthenticatedUser } = useSession();

  const [voterId, setVoterId] = useState("");
  const [otpCode, setOtpCode] = useState("");
  const [otpRequested, setOtpRequested] = useState(false);
  const [maskedContact, setMaskedContact] = useState<string | null>(null);
  const [showForgotId, setShowForgotId] = useState(false);
  const [cooldown, setCooldown] = useState(0);
  const [loadingReq, setLoadingReq] = useState(false);
  const [loadingVer, setLoadingVer] = useState(false);
  const [status, setStatus] = useState<{ variant: "info" | "success" | "error"; text: string } | null>(null);

  useEffect(() => {
    if (cooldown <= 0) return;
    const id = window.setTimeout(() => setCooldown((c) => c - 1), 1000);
    return () => window.clearTimeout(id);
  }, [cooldown]);

  async function requestLoginOtp() {
    const trimmed = voterId.trim();
    if (trimmed.length < 3) {
      setStatus({ variant: "error", text: t("invalidVoterId") });
      return;
    }
    setStatus(null);
    setLoadingReq(true);
    try {
      const res = await fetch(`${API_BASE}/api/auth/login/otp-request`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ voter_id: trimmed, language: i18n.language }),
      });
      const data = await res.json();
      if (!res.ok) {
        setStatus({ variant: "error", text: data.detail || t("otpDeliveryUnavailable") });
        return;
      }
      setOtpRequested(true);
      setCooldown(30);
      setMaskedContact(data.masked_contact || null);
      setStatus({
        variant: "info",
        text: data.masked_contact
          ? t("loginOtpSentHint", { contact: data.masked_contact })
          : t("loginOtpSentGeneric"),
      });
    } catch {
      setStatus({ variant: "error", text: t("otpDeliveryUnavailable") });
    } finally {
      setLoadingReq(false);
    }
  }

  async function verifyLoginOtp() {
    const trimmed = voterId.trim();
    if (otpCode.trim().length !== 6) {
      setStatus({ variant: "error", text: t("loginOtpInvalid") });
      return;
    }
    setStatus(null);
    setLoadingVer(true);
    try {
      const res = await fetch(`${API_BASE}/api/auth/login/otp-verify`, {
        method: "POST",
        credentials: "include",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ voter_id: trimmed, code: otpCode.trim() }),
      });
      const data = await res.json();
      if (res.ok && data.authenticated) {
        setAuthenticatedUser(
          { authenticated: true, role: "voter", sub: data.sub || trimmed, full_name: data.full_name },
          data.access_token
        );
        navigate("/ballot");
      } else {
        setStatus({ variant: "error", text: t("loginOtpInvalid") });
      }
    } catch {
      setStatus({ variant: "error", text: t("loginOtpInvalid") });
    } finally {
      setLoadingVer(false);
    }
  }

  const steps = [
    { id: "identity", label: t("stepIdentity") },
    { id: "otp", label: t("otpTitle") },
    { id: "ballot", label: t("stepBallot") },
  ];

  return (
    <>
      <Stepper steps={steps} activeIndex={otpRequested ? 1 : 0} />

      <div className="vv-two-col">
        <div>
          <Card title={t("voterEntryTitle")}>
            <div style={{ display: "flex", gap: "var(--space-3)", flexWrap: "wrap", alignItems: "flex-end" }}>
              <div style={{ flex: 1, minWidth: 220 }}>
                <Input
                  label={t("voterIdLabel")}
                  prefixIcon={<User size={16} strokeWidth={1.75} />}
                  value={voterId}
                  onChange={(e) => setVoterId(e.target.value)}
                  placeholder="e.g. ABC123"
                  disabled={loadingReq || loadingVer}
                />
              </div>
              <Button onClick={requestLoginOtp} loading={loadingReq} disabled={cooldown > 0}>
                <Mail size={16} strokeWidth={1.75} />
                <span>{cooldown > 0 ? t("resendIn", { seconds: cooldown }) : t("requestOtp")}</span>
              </Button>
            </div>

            {otpRequested && (
              <div style={{ marginTop: "var(--space-4)", display: "flex", flexDirection: "column", gap: "var(--space-3)" }}>
                {maskedContact && (
                  <p style={{ margin: 0, fontSize: "var(--text-sm)", color: "var(--text-muted)" }}>
                    {t("loginOtpSentHint", { contact: maskedContact })}
                  </p>
                )}
                <OtpInput
                  label={t("loginOtpCodeLabel")}
                  value={otpCode}
                  onChange={setOtpCode}
                />
                <div>
                  <Button onClick={verifyLoginOtp} loading={loadingVer} disabled={otpCode.trim().length !== 6}>
                    {t("verifyOtp")}
                  </Button>
                </div>
              </div>
            )}

            <div style={{ marginTop: "var(--space-3)" }}>
              <Button variant="ghost" size="sm" onClick={() => setShowForgotId((prev) => !prev)}>
                {t("forgotId.toggleBtn")}
              </Button>
            </div>
            {showForgotId && <ForgotVoterId />}

            {status && (
              <Alert variant={status.variant} style={{ marginTop: "var(--space-3)" }}>
                {status.text}
              </Alert>
            )}
          </Card>
        </div>

        <aside aria-label="Process information">
          <Card title={t("whatHappensNextTitle")}>
            <p style={{ marginTop: 0, fontSize: "var(--text-sm)", color: "var(--text-muted)" }}>
              {otpRequested ? t("nextStepOtpDesc") : t("nextStepIdDesc")}
            </p>
            <Alert variant="info">
              <div style={{ display: "flex", alignItems: "center", gap: "var(--space-2)" }}>
                <Lock size={16} strokeWidth={1.75} />
                <span>{t("privacyNoteShort")}</span>
              </div>
            </Alert>
          </Card>
        </aside>
      </div>
    </>
  );
}
