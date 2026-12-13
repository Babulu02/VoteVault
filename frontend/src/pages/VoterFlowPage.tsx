import { useState } from "react";
import { Lock, User } from "lucide-react";
import { useTranslation } from "react-i18next";
import { useNavigate } from "react-router-dom";
import FaceChallenge from "../components/FaceChallenge";
import ForgotVoterId from "../components/ForgotVoterId";
import OtpVerification from "../components/OtpVerification";
import { Alert, Button, Card, Input, Stepper } from "../components/ui";

const API_BASE = import.meta.env.VITE_API_BASE_URL || "http://127.0.0.1:8000";

export default function VoterFlowPage() {
  const { t } = useTranslation();
  const navigate = useNavigate();

  const [voterId, setVoterId] = useState("");
  const [showForgotId, setShowForgotId] = useState(false);
  const [step, setStep] = useState<number>(0);
  const [enrolled, setEnrolled] = useState<boolean>(false);
  const [fallbackMode, setFallbackMode] = useState<boolean>(false);
  const [statusError, setStatusError] = useState<string>("");
  const [checking, setChecking] = useState<boolean>(false);

  async function checkVoterStatus() {
    const trimmed = voterId.trim();
    if (trimmed.length < 3) {
      setStatusError(t("invalidVoterId"));
      return;
    }
    setStatusError("");
    setChecking(true);
    try {
      const res = await fetch(`${API_BASE}/api/session/voter-status`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ voter_id: trimmed }),
      });
      const data = await res.json();
      setEnrolled(Boolean(data.enrolled));
      if (data.face_locked || data.otp_fallback_triggered) {
        setFallbackMode(true);
        setStep(2);
      } else {
        setFallbackMode(false);
        setStep(1);
      }
    } catch (err) {
      setStatusError(t("errorPrefix", { message: err instanceof Error ? err.message : String(err) }));
    } finally {
      setChecking(false);
    }
  }

  const steps = [
    { id: "identity", label: t("stepIdentity") },
    { id: "verification", label: t("stepVerification") },
    { id: "ballot", label: t("stepBallot") },
  ];

  const activeStepperIndex = step === 0 || step === 1 ? 0 : 1;

  return (
    <>
      <Stepper steps={steps} activeIndex={activeStepperIndex} />

      <div className="vv-two-col">
        <div>
          {step === 0 && (
            <Card title={t("voterEntryTitle")}>
              <div style={{ display: "flex", gap: "var(--space-3)", flexWrap: "wrap", alignItems: "flex-end" }}>
                <div style={{ flex: 1, minWidth: 220 }}>
                  <Input
                    label={t("voterIdLabel")}
                    prefixIcon={<User size={16} strokeWidth={1.75} />}
                    value={voterId}
                    onChange={(e) => setVoterId(e.target.value)}
                    placeholder="e.g. ABC123"
                  />
                </div>
                <Button onClick={checkVoterStatus} loading={checking}>
                  {t("continueBtn")}
                </Button>
              </div>
              <div style={{ marginTop: "var(--space-3)" }}>
                <Button variant="ghost" size="sm" onClick={() => setShowForgotId((prev) => !prev)}>
                  {t("forgotId.toggleBtn")}
                </Button>
              </div>
              {showForgotId && <ForgotVoterId />}
              {statusError && (
                <Alert variant="error" style={{ marginTop: "var(--space-3)" }}>
                  {statusError}
                </Alert>
              )}
            </Card>
          )}

          {step === 1 && (
            <FaceChallenge
              key={enrolled ? "face-verify" : "face-enroll"}
              initialVoterId={voterId}
              initialMode={enrolled ? "verify" : "enroll"}
              onContinue={(vid, mode) => {
                setVoterId(vid);
                if (mode === "enroll") {
                  setEnrolled(true);
                } else {
                  setStep(2);
                }
              }}
              onUseOtpFallback={(vid) => {
                setVoterId(vid);
                setFallbackMode(true);
                setStep(2);
              }}
            />
          )}

          {step === 2 && (
            <OtpVerification
              initialVoterId={voterId}
              initialFallback={fallbackMode}
              onContinue={() => navigate("/ballot")}
            />
          )}
        </div>

        <aside aria-label="Process information">
          <Card title={t("whatHappensNextTitle")}>
            <p style={{ marginTop: 0, fontSize: "var(--text-sm)", color: "var(--text-muted)" }}>
              {step === 0
                ? t("nextStepIdDesc")
                : step === 1
                ? t("nextStepFaceDesc")
                : t("nextStepOtpDesc")}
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
