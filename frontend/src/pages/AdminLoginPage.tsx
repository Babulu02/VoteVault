import { FormEvent, useState } from "react";
import { useTranslation } from "react-i18next";
import { useNavigate } from "react-router-dom";
import { BrowserProvider } from "ethers";
import { Alert, Button, Card, Input } from "../components/ui";
import { useSession } from "../context/SessionContext";

const API_BASE = import.meta.env.VITE_API_BASE_URL || "http://127.0.0.1:8000";

export default function AdminLoginPage() {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const { setAuthenticatedUser } = useSession();

  const [mode, setMode] = useState<"credentials" | "wallet">("credentials");
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [credOtpStep, setCredOtpStep] = useState(false);
  const [credOtpCode, setCredOtpCode] = useState("");
  const [busy, setBusy] = useState(false);

  const [address, setAddress] = useState("");
  const [otpSent, setOtpSent] = useState(false);
  const [emailCode, setEmailCode] = useState("");
  const [status, setStatus] = useState<{ variant: "info" | "error"; text: string } | null>(null);

  async function handlePasswordLogin(e: FormEvent) {
    e.preventDefault();
    setStatus(null);
    setBusy(true);
    try {
      const payload: Record<string, string> = { username: username.trim(), password };
      if (credOtpStep) {
        payload.otp_code = credOtpCode.trim();
      }
      const res = await fetch(`${API_BASE}/api/auth/admin/login`, {
        method: "POST",
        credentials: "include",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) {
        setStatus({ variant: "error", text: t("adminLoginFailed") });
        return;
      }
      if (data.status === "otp_required") {
        setCredOtpStep(true);
        setStatus({ variant: "info", text: t("adminCredentialOtpSent") });
        return;
      }
      setAuthenticatedUser({ authenticated: true, role: "admin", sub: data.sub }, data.access_token);
      navigate("/admin");
    } catch {
      setStatus({ variant: "error", text: t("adminLoginFailed") });
    } finally {
      setBusy(false);
    }
  }

  async function signSiweChallenge() {
    setStatus(null);
    try {
      if (!window.ethereum) {
        setStatus({ variant: "error", text: t("metamaskRequiredAdmin") });
        return;
      }
      const provider = new BrowserProvider(window.ethereum);
      await provider.send("eth_requestAccounts", []);
      const signer = await provider.getSigner();
      const addr = await signer.getAddress();
      setAddress(addr);

      const nonceRes = await fetch(`${API_BASE}/api/session/admin/nonce`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ address: addr }),
      });
      const nonceData = await nonceRes.json();
      if (!nonceRes.ok) {
        setStatus({ variant: "error", text: t("adminLoginFailed") });
        return;
      }

      const signature = await signer.signMessage(nonceData.message);
      const sigRes = await fetch(`${API_BASE}/api/session/admin/verify-signature`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ address: addr, nonce: nonceData.nonce, signature }),
      });
      const sigData = await sigRes.json();
      if (!sigRes.ok) {
        setStatus({ variant: "error", text: t("adminLoginFailed") });
        return;
      }

      setOtpSent(true);
      setStatus({ variant: "info", text: t("adminOtpSent", { email: sigData.admin_email }) });
    } catch {
      setStatus({ variant: "error", text: t("adminLoginFailed") });
    }
  }

  async function verifyAdminOtp() {
    const res = await fetch(`${API_BASE}/api/session/admin/verify-otp`, {
      method: "POST",
      credentials: "include",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ address, email_code: emailCode }),
    });
    const data = await res.json();
    if (!res.ok) {
      setStatus({ variant: "error", text: t("adminLoginFailed") });
      return;
    }
    setAuthenticatedUser({ authenticated: true, role: "admin", sub: data.sub }, data.access_token);
    navigate("/admin");
  }

  return (
    <div style={{ maxWidth: 520, margin: "0 auto" }}>
      <Card title={t("adminLoginTitle")}>
        <p style={{ color: "var(--color-text-muted)", fontSize: "var(--text-sm)", marginTop: 0 }}>
          {t("adminLoginDesc")}
        </p>

        <div style={{ display: "flex", gap: "var(--space-2)", marginBottom: "var(--space-4)" }}>
          <Button
            size="sm"
            variant={mode === "credentials" ? "primary" : "secondary"}
            onClick={() => setMode("credentials")}
          >
            {t("usernamePasswordTab")}
          </Button>
          <Button
            size="sm"
            variant={mode === "wallet" ? "primary" : "secondary"}
            onClick={() => setMode("wallet")}
          >
            {t("signWithWalletBtn")}
          </Button>
        </div>

        {mode === "credentials" ? (
          <form onSubmit={handlePasswordLogin} style={{ display: "flex", flexDirection: "column", gap: "var(--space-3)" }}>
            <Input
              label={t("usernameLabel")}
              value={username}
              onChange={(e) => setUsername(e.target.value)}
              placeholder={t("usernamePlaceholder")}
              disabled={credOtpStep || busy}
              required
            />
            <Input
              label={t("passwordLabel")}
              type="password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder={t("passwordPlaceholder")}
              disabled={credOtpStep || busy}
              required
            />
            {credOtpStep && (
              <Input
                label={t("emailOtpPlaceholder")}
                value={credOtpCode}
                onChange={(e) => setCredOtpCode(e.target.value)}
                placeholder={t("otpSixDigitPlaceholder")}
                inputMode="numeric"
                maxLength={6}
                required
              />
            )}
            <Button type="submit" disabled={busy}>
              {credOtpStep ? t("verifyOtp") : t("signInBtn")}
            </Button>
          </form>
        ) : !otpSent ? (
          <Button onClick={signSiweChallenge}>{t("signWithWalletBtn")}</Button>
        ) : (
          <div style={{ display: "flex", gap: "var(--space-3)", flexWrap: "wrap", alignItems: "flex-end" }}>
            <Input
              label={t("emailOtpPlaceholder")}
              value={emailCode}
              onChange={(e) => setEmailCode(e.target.value)}
              placeholder={t("otpSixDigitPlaceholder")}
            />
            <Button onClick={verifyAdminOtp}>{t("verifyOtp")}</Button>
          </div>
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
