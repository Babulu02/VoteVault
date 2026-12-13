import { FormEvent, useState } from "react";
import { useTranslation } from "react-i18next";
import { useNavigate } from "react-router-dom";
import { Alert, Button, Card, Input } from "../components/ui";
import { useSession } from "../context/SessionContext";

const API_BASE = import.meta.env.VITE_API_BASE_URL || "http://127.0.0.1:8000";

export default function ApproverLoginPage() {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const { setAuthenticatedUser } = useSession();

  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [otpCode, setOtpCode] = useState("");
  const [step, setStep] = useState<"credentials" | "otp" | "change_password">("credentials");
  const [tempToken, setTempToken] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [status, setStatus] = useState<{ variant: "info" | "error" | "success"; text: string } | null>(null);

  async function handleLoginSubmit(e: FormEvent) {
    e.preventDefault();
    setStatus(null);
    setBusy(true);
    try {
      const payload: Record<string, string> = { username: username.trim(), password };
      if (step === "otp") {
        payload.otp_code = otpCode.trim();
      }
      const res = await fetch(`${API_BASE}/api/auth/approver/login`, {
        method: "POST",
        credentials: "include",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) {
        setStatus({ variant: "error", text: t("approverLoginFailed") });
        return;
      }

      if (data.status === "otp_required") {
        setStep("otp");
        setStatus({ variant: "info", text: t("approverOtpSent") });
        return;
      }

      if (data.must_change_password) {
        setTempToken(data.access_token || "");
        setStep("change_password");
        setStatus({ variant: "info", text: t("approverChangePasswordPrompt") });
        return;
      }

      setAuthenticatedUser({ authenticated: true, role: "approver", sub: data.sub }, data.access_token);
      navigate("/approver");
    } catch {
      setStatus({ variant: "error", text: t("approverLoginFailed") });
    } finally {
      setBusy(false);
    }
  }

  async function handleChangePassword(e: FormEvent) {
    e.preventDefault();
    setStatus(null);
    if (newPassword !== confirmPassword) {
      setStatus({ variant: "error", text: t("passwordsDoNotMatch") });
      return;
    }
    setBusy(true);
    try {
      const res = await fetch(`${API_BASE}/api/auth/approver/change-password`, {
        method: "POST",
        credentials: "include",
        headers: {
          "Content-Type": "application/json",
          ...(tempToken ? { Authorization: `Bearer ${tempToken}` } : {}),
        },
        body: JSON.stringify({
          new_password: newPassword,
          new_password_confirm: confirmPassword,
        }),
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) {
        setStatus({ variant: "error", text: t("approverPasswordChangeFailed") });
        return;
      }
      setAuthenticatedUser({ authenticated: true, role: "approver", sub: data.sub }, data.access_token);
      navigate("/approver");
    } catch {
      setStatus({ variant: "error", text: t("approverPasswordChangeFailed") });
    } finally {
      setBusy(false);
    }
  }

  return (
    <div style={{ maxWidth: 480, margin: "0 auto" }}>
      <Card title={t("approverLoginTitle")}>
        <p style={{ color: "var(--color-text-muted)", fontSize: "var(--text-sm)", marginTop: 0 }}>
          {t("approverLoginDesc")}
        </p>

        {step !== "change_password" ? (
          <form onSubmit={handleLoginSubmit} style={{ display: "flex", flexDirection: "column", gap: "var(--space-3)" }}>
            <Input
              label={t("usernameLabel")}
              value={username}
              onChange={(e) => setUsername(e.target.value)}
              placeholder={t("usernamePlaceholder")}
              disabled={step === "otp" || busy}
              required
            />
            <Input
              label={t("passwordLabel")}
              type="password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder={t("passwordPlaceholder")}
              disabled={step === "otp" || busy}
              required
            />
            {step === "otp" && (
              <Input
                label={t("emailOtpPlaceholder")}
                value={otpCode}
                onChange={(e) => setOtpCode(e.target.value)}
                placeholder={t("otpSixDigitPlaceholder")}
                inputMode="numeric"
                maxLength={6}
                required
              />
            )}
            <Button type="submit" disabled={busy}>
              {step === "otp" ? t("verifyOtp") : t("signInBtn")}
            </Button>
          </form>
        ) : (
          <form onSubmit={handleChangePassword} style={{ display: "flex", flexDirection: "column", gap: "var(--space-3)" }}>
            <Input
              label={t("newPasswordLabel")}
              type="password"
              value={newPassword}
              onChange={(e) => setNewPassword(e.target.value)}
              placeholder={t("newPasswordPlaceholder")}
              required
            />
            <Input
              label={t("confirmPasswordLabel")}
              type="password"
              value={confirmPassword}
              onChange={(e) => setConfirmPassword(e.target.value)}
              placeholder={t("confirmPasswordPlaceholder")}
              required
            />
            <Button type="submit" disabled={busy}>
              {t("updatePasswordBtn")}
            </Button>
          </form>
        )}

        {status && (
          <Alert variant={status.variant} style={{ marginTop: "var(--space-3)" }}>
            {status.text}
          </Alert>
        )}
      </Card>
    </div>
  );
}
