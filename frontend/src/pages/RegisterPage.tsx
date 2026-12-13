import { useCallback, useEffect, useReducer, useRef, useState } from "react";
import { Check, Lock, Mail, ScanFace, ShieldCheck, Smartphone, User } from "lucide-react";
import { useTranslation } from "react-i18next";
import { useNavigate } from "react-router-dom";
import {
  CAPTURED_CONFIRM_MS,
  faceReducer,
  HOLD_DURATION_MS,
  initialFaceState,
  POSE_TIMEOUT_MS,
  Pose,
} from "../components/faceMachine";
import { Alert, Badge, Button, Card, CopyField, Input, OtpInput, Stepper } from "../components/ui";
import { computeAgeFromDob, formatAadhaar, isValidAadhaar } from "../utils/aadhaar";

const API_BASE = import.meta.env.VITE_API_BASE_URL || "http://127.0.0.1:8000";
const POLL_MS = 180;

function passwordStrength(pwd: string): "weak" | "fair" | "strong" {
  let score = 0;
  if (pwd.length >= 12) score++;
  if (/[A-Z]/.test(pwd) && /[a-z]/.test(pwd)) score++;
  if (/\d/.test(pwd)) score++;
  if (/[^A-Za-z0-9]/.test(pwd)) score++;
  if (score >= 4) return "strong";
  if (score >= 2) return "fair";
  return "weak";
}

export default function RegisterPage() {
  const { t, i18n } = useTranslation();
  const navigate = useNavigate();

  const [roleTab, setRoleTab] = useState<"voter" | "admin">("voter");

  // --- Voter 5-step wizard state (placeholders only, no prefilled values) ---
  const [step, setStep] = useState<number>(0);
  const [fullName, setFullName] = useState("");
  const [dob, setDob] = useState("");
  const [aadhaar, setAadhaar] = useState("");
  const [contactChannel, setContactChannel] = useState<"email" | "sms">("email");
  const [contactValue, setContactValue] = useState("");
  const [otpCode, setOtpCode] = useState("");
  const [otpSent, setOtpSent] = useState(false);
  const [verificationToken, setVerificationToken] = useState("");
  const [consentAccepted, setConsentAccepted] = useState(false);
  const [pin, setPin] = useState("");
  const [pinConfirm, setPinConfirm] = useState("");
  const [generatedVoterId, setGeneratedVoterId] = useState("");
  const [stepError, setStepError] = useState("");
  const [busy, setBusy] = useState(false);

  // Face scan state machine for Step 3
  const [faceState, faceDispatch] = useReducer(faceReducer, initialFaceState());
  const videoRef = useRef<HTMLVideoElement | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const holdStartRef = useRef<number | null>(null);
  const burstRef = useRef<string[]>([]);
  const inFlightRef = useRef(false);
  const [poseHint, setPoseHint] = useState("");

  const stopCamera = useCallback(() => {
    if (streamRef.current) {
      streamRef.current.getTracks().forEach((tr) => tr.stop());
      streamRef.current = null;
    }
    if (videoRef.current) {
      videoRef.current.srcObject = null;
    }
    holdStartRef.current = null;
    burstRef.current = [];
  }, []);

  useEffect(() => {
    if (faceState.phase === "IDLE" || faceState.phase === "SUCCESS" || faceState.phase === "FAILED" || faceState.phase === "SUBMITTING") {
      stopCamera();
    }
  }, [faceState.phase, stopCamera]);

  useEffect(() => () => stopCamera(), [stopCamera]);

  useEffect(() => {
    if (faceState.phase === "CAPTURED") {
      const id = window.setTimeout(() => faceDispatch({ type: "NEXT_POSE" }), CAPTURED_CONFIRM_MS);
      return () => window.clearTimeout(id);
    }
  }, [faceState.phase]);

  useEffect(() => {
    if (faceState.phase === "SUBMITTING" && faceState.captured.length === 3) {
      setStep(3); // Advance to Step 4 (PIN)
    }
  }, [faceState.phase, faceState.captured.length]);

  useEffect(() => {
    if (faceState.phase !== "POSITIONING" && faceState.phase !== "HOLDING") return;
    const id = window.setTimeout(() => faceDispatch({ type: "POSE_TIMEOUT", message: t("poseTimeout") }), POSE_TIMEOUT_MS);
    return () => window.clearTimeout(id);
  }, [faceState.phase, faceState.stepIdx, t]);

  useEffect(() => {
    if (faceState.phase !== "POSITIONING" && faceState.phase !== "HOLDING") return;
    let cancelled = false;
    const currentPose = faceState.poses[faceState.stepIdx];
    const controller = new AbortController();

    const tick = async () => {
      if (cancelled || document.hidden || inFlightRef.current) return;
      if (!videoRef.current || videoRef.current.videoWidth === 0) return;

      const canvas = document.createElement("canvas");
      canvas.width = videoRef.current.videoWidth;
      canvas.height = videoRef.current.videoHeight;
      const ctx = canvas.getContext("2d");
      if (!ctx) return;
      ctx.drawImage(videoRef.current, 0, 0, canvas.width, canvas.height);
      const image = canvas.toDataURL("image/jpeg", 0.9);

      inFlightRef.current = true;
      try {
        const res = await fetch(`${API_BASE}/api/face/pose-preview`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ image, target_pose: currentPose }),
          signal: controller.signal,
        });
        if (!res.ok || cancelled || document.hidden) return;
        const st = await res.json();
        setPoseHint(st.hint || "");

        if (st.quality_ok && st.position_ok && st.detected_pose === currentPose) {
          const now = performance.now();
          if (holdStartRef.current === null) {
            holdStartRef.current = now;
            faceDispatch({ type: "POSE_ALIGNED" });
          }
          burstRef.current = [...burstRef.current.slice(-4), image];
          const elapsed = now - holdStartRef.current;
          const pct = Math.min(100, Math.round((elapsed / HOLD_DURATION_MS) * 100));
          faceDispatch({ type: "HOLD_TICK", progress: pct });

          if (elapsed >= HOLD_DURATION_MS && burstRef.current.length >= 3) {
            const poseBurst = burstRef.current.slice(0, 5);
            holdStartRef.current = null;
            burstRef.current = [];
            faceDispatch({
              type: "POSE_CAPTURED",
              images: poseBurst,
              message: t("poseCaptured", { pose: currentPose }),
            });
          }
        } else if (holdStartRef.current !== null) {
          holdStartRef.current = null;
          burstRef.current = [];
          faceDispatch({ type: "POSE_LOST" });
        }
      } catch {
        // Ignore aborted preview frames
      } finally {
        inFlightRef.current = false;
      }
    };

    const intervalId = window.setInterval(tick, POLL_MS);
    return () => {
      cancelled = true;
      controller.abort();
      window.clearInterval(intervalId);
    };
  }, [faceState.phase, faceState.poses, faceState.stepIdx, t]);

  async function startVoterCamera() {
    if (!consentAccepted) {
      setStepError(t("register.consentCheckbox"));
      return;
    }
    setStepError("");
    faceDispatch({ type: "SET_MODE", mode: "enroll" });
    faceDispatch({ type: "START_CAMERA" });
    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        video: { width: { ideal: 640 }, height: { ideal: 480 }, facingMode: "user" },
      });
      streamRef.current = stream;
      if (videoRef.current) {
        videoRef.current.srcObject = stream;
        await videoRef.current.play();
      }
      faceDispatch({ type: "CAMERA_READY", poses: ["center", "left", "right"] as Pose[], nonce: null });
    } catch {
      faceDispatch({ type: "SUBMIT_ERROR", message: t("cameraDenied") });
    }
  }

  async function sendVoterRegOtp() {
    setStepError("");
    setBusy(true);
    try {
      const res = await fetch(`${API_BASE}/api/voter/register/otp`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ contact_channel: contactChannel, contact_value: contactValue.trim() }),
      });
      const data = await res.json();
      if (res.ok) {
        setOtpSent(true);
      } else {
        setStepError(data.detail || "Failed to send OTP");
      }
    } catch (err) {
      setStepError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  }

  async function validateStep1AndAdvance() {
    setStepError("");
    if (fullName.trim().length < 2) {
      setStepError(t("register.fullNamePlaceholder"));
      return;
    }
    const age = computeAgeFromDob(dob);
    if (age === null || age < 18) {
      setStepError(t("register.under18Error"));
      return;
    }
    if (!isValidAadhaar(aadhaar)) {
      setStepError(t("register.aadhaarInvalid"));
      return;
    }
    if (!otpSent || otpCode.length !== 6) {
      setStepError(t("register.otpLabel"));
      return;
    }
    if (!verificationToken) {
      setBusy(true);
      try {
        const res = await fetch(`${API_BASE}/api/voter/register/verify-otp`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            contact_channel: contactChannel,
            contact_value: contactValue.trim(),
            otp_code: otpCode.trim(),
          }),
        });
        const data = await res.json().catch(() => ({}));
        if (!res.ok || !data.verification_token) {
          setStepError(data.detail || "Invalid or expired verification code");
          return;
        }
        setVerificationToken(data.verification_token);
      } catch (err) {
        setStepError(err instanceof Error ? err.message : String(err));
        return;
      } finally {
        setBusy(false);
      }
    }
    setStep(1);
  }

  async function submitVoterRegistration() {
    setStepError("");
    if (!/^\d{4}$/.test(pin) || pin === "0000" || pin === "1234" || /^(\d)\1{3}$/.test(pin)) {
      setStepError(t("pin.invalid"));
      return;
    }
    if (pin !== pinConfirm) {
      setStepError(t("pin.mismatch"));
      return;
    }
    const frames: Record<string, string[]> = {};
    faceState.captured.forEach((item) => {
      frames[item.pose] = item.images;
    });

    setBusy(true);
    try {
      const res = await fetch(`${API_BASE}/api/voter/register`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          full_name: fullName.trim(),
          date_of_birth: dob,
          aadhaar,
          contact_channel: contactChannel,
          contact_value: contactValue.trim(),
          otp_code: otpCode,
          verification_token: verificationToken,
          consent_accepted: consentAccepted,
          consent_text: t("register.consentCheckbox"),
          frames,
          pin,
          pin_confirm: pinConfirm,
          language: i18n.language,
        }),
      });
      const data = await res.json();
      if (res.ok) {
        setGeneratedVoterId(data.voter_id);
        setStep(4);
      } else {
        setStepError(data.detail || "Registration failed");
      }
    } catch (err) {
      setStepError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  }

  // --- Admin Registration State ---
  const [adminUser, setAdminUser] = useState("");
  const [adminName, setAdminName] = useState("");
  const [adminEmail, setAdminEmail] = useState("");
  const [adminAadhaar, setAdminAadhaar] = useState("");
  const [adminPwd, setAdminPwd] = useState("");
  const [adminPwdConfirm, setAdminPwdConfirm] = useState("");
  const [adminOtp, setAdminOtp] = useState("");
  const [adminOtpSent, setAdminOtpSent] = useState(false);
  const [adminSubmitted, setAdminSubmitted] = useState(false);
  const [adminStatus, setAdminStatus] = useState<{ variant: "info" | "success" | "error"; text: string } | null>(null);

  async function sendAdminRegOtp() {
    setAdminStatus(null);
    setBusy(true);
    try {
      const res = await fetch(`${API_BASE}/api/auth/admin/register-otp`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email: adminEmail.trim() }),
      });
      const data = await res.json().catch(() => ({}));
      if (res.ok) {
        setAdminOtpSent(true);
        setAdminStatus({ variant: "info", text: t("register.otpSentNote") });
      } else {
        const msg = typeof data.detail === "string" ? data.detail : "Failed to send OTP";
        setAdminStatus({ variant: "error", text: msg });
      }
    } catch {
      setAdminStatus({ variant: "error", text: "Unable to reach backend server." });
    } finally {
      setBusy(false);
    }
  }

  async function submitAdminRegistration() {
    setAdminStatus(null);
    if (!isValidAadhaar(adminAadhaar)) {
      setAdminStatus({ variant: "error", text: t("register.aadhaarInvalid") });
      return;
    }
    setBusy(true);
    try {
      const res = await fetch(`${API_BASE}/api/auth/admin/register`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          username: adminUser.trim(),
          full_name: adminName.trim(),
          password: adminPwd,
          password_confirm: adminPwdConfirm,
          email: adminEmail.trim(),
          aadhaar: adminAadhaar,
          otp_code: adminOtp,
        }),
      });
      const data = await res.json().catch(() => ({}));
      if (res.ok) {
        setAdminSubmitted(true);
        setAdminStatus({ variant: "success", text: t("register.adminPendingNotice") });
      } else {
        const msg =
          typeof data.detail === "string"
            ? data.detail
            : Array.isArray(data.detail) && data.detail[0]?.msg
            ? String(data.detail[0].msg)
            : "Admin registration failed";
        setAdminStatus({ variant: "error", text: msg });
      }
    } catch {
      setAdminStatus({ variant: "error", text: "Unable to reach backend server." });
    } finally {
      setBusy(false);
    }
  }

  const strength = passwordStrength(adminPwd);
  const voterSteps = [
    { id: "details", label: t("register.stepDetails") },
    { id: "consent", label: t("register.stepConsent") },
    { id: "face", label: t("register.stepFace") },
    { id: "pin", label: t("register.stepPin") },
    { id: "done", label: t("register.stepDone") },
  ];

  return (
    <div style={{ display: "grid", gap: "var(--space-4)" }}>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "var(--space-3)" }}>
        <h1 style={{ margin: 0, fontSize: "var(--text-2xl)" }}>{t("register.title")}</h1>
        <div role="tablist" aria-label="Registration role" style={{ display: "flex", gap: "var(--space-2)" }}>
          <Button
            role="tab"
            aria-selected={roleTab === "voter"}
            variant={roleTab === "voter" ? "primary" : "secondary"}
            onClick={() => setRoleTab("voter")}
          >
            {t("register.voterTab")}
          </Button>
          <Button
            role="tab"
            aria-selected={roleTab === "admin"}
            variant={roleTab === "admin" ? "primary" : "secondary"}
            onClick={() => setRoleTab("admin")}
          >
            {t("register.adminTab")}
          </Button>
        </div>
      </div>

      {roleTab === "voter" ? (
        <>
          <Stepper steps={voterSteps} activeIndex={step} />
          <Card>
            {step === 0 && (
              <div style={{ display: "grid", gap: "var(--space-4)" }}>
                <Input
                  label={t("register.fullNameLabel")}
                  prefixIcon={<User size={16} strokeWidth={1.75} />}
                  value={fullName}
                  onChange={(e) => setFullName(e.target.value)}
                  placeholder={t("register.fullNamePlaceholder")}
                />
                <Input
                  label={t("register.dobLabel")}
                  type="date"
                  value={dob}
                  onChange={(e) => setDob(e.target.value)}
                  helperText={t("register.dobSelfDeclaredNote")}
                />
                <Input
                  label={t("register.aadhaarLabel")}
                  inputMode="numeric"
                  maxLength={14}
                  value={aadhaar}
                  onChange={(e) => setAadhaar(formatAadhaar(e.target.value))}
                  placeholder={t("register.aadhaarPlaceholder")}
                />

                <div>
                  <div style={{ fontSize: "var(--text-sm)", fontWeight: 600, marginBottom: "var(--space-2)" }}>
                    {t("register.contactChannelLabel")}
                  </div>
                  <div style={{ display: "flex", gap: "var(--space-2)", marginBottom: "var(--space-3)" }}>
                    <Button
                      size="sm"
                      variant={contactChannel === "email" ? "primary" : "secondary"}
                      onClick={() => {
                        setContactChannel("email");
                        setContactValue("");
                        setOtpSent(false);
                      }}
                    >
                      <Mail size={14} strokeWidth={1.75} />
                      <span>{t("register.channelEmail")}</span>
                    </Button>
                    <Button
                      size="sm"
                      variant={contactChannel === "sms" ? "primary" : "secondary"}
                      onClick={() => {
                        setContactChannel("sms");
                        setContactValue("");
                        setOtpSent(false);
                      }}
                    >
                      <Smartphone size={14} strokeWidth={1.75} />
                      <span>{t("register.channelSms")}</span>
                    </Button>
                  </div>
                  <div style={{ display: "flex", gap: "var(--space-3)", flexWrap: "wrap", alignItems: "flex-end" }}>
                    <div style={{ flex: 1, minWidth: 220 }}>
                      <Input
                        label={contactChannel === "email" ? t("register.channelEmail") : t("register.channelSms")}
                        value={contactValue}
                        onChange={(e) => setContactValue(e.target.value)}
                        placeholder={contactChannel === "email" ? t("register.emailPlaceholder") : t("register.phonePlaceholder")}
                      />
                    </div>
                    <Button variant="secondary" onClick={sendVoterRegOtp} loading={busy}>
                      {t("register.sendOtpBtn")}
                    </Button>
                  </div>
                </div>

                {otpSent && (
                  <OtpInput idPrefix="vreg-otp" label={t("register.otpLabel")} value={otpCode} onChange={setOtpCode} />
                )}

                {stepError && <Alert variant="error">{stepError}</Alert>}
                <div style={{ display: "flex", justifyContent: "flex-end" }}>
                  <Button onClick={validateStep1AndAdvance}>{t("register.nextBtn")}</Button>
                </div>
              </div>
            )}

            {step === 1 && (
              <div style={{ display: "grid", gap: "var(--space-4)" }}>
                <h2 style={{ margin: 0, fontSize: "var(--text-lg)" }}>{t("register.privacyTitle")}</h2>
                <Alert variant="info">{t("register.privacySummary")}</Alert>
                <label style={{ display: "flex", alignItems: "flex-start", gap: "var(--space-2)", minHeight: 44, cursor: "pointer" }}>
                  <input
                    type="checkbox"
                    checked={consentAccepted}
                    onChange={(e) => {
                      setConsentAccepted(e.target.checked);
                      setStepError("");
                    }}
                    style={{ marginTop: 4 }}
                  />
                  <span>{t("register.consentCheckbox")}</span>
                </label>
                {stepError && <Alert variant="error">{stepError}</Alert>}
                <div style={{ display: "flex", justifyContent: "space-between", gap: "var(--space-3)" }}>
                  <Button variant="secondary" onClick={() => setStep(0)}>{t("register.backBtn")}</Button>
                  <Button disabled={!consentAccepted} onClick={() => setStep(2)}>
                    {t("register.nextBtn")}
                  </Button>
                </div>
              </div>
            )}

            {step === 2 && (
              <div style={{ display: "grid", gap: "var(--space-4)" }}>
                <p style={{ margin: 0 }}>{t("register.facePrompt")}</p>
                <div style={{ display: "flex", gap: "var(--space-3)", flexWrap: "wrap" }}>
                  <Button
                    onClick={startVoterCamera}
                    disabled={!consentAccepted || faceState.phase === "POSITIONING" || faceState.phase === "HOLDING"}
                  >
                    <ScanFace size={16} strokeWidth={1.75} />
                    <span>{t("register.startScanBtn")}</span>
                  </Button>
                </div>
                <div className="vv-video-frame">
                  <video ref={videoRef} playsInline muted style={{ width: "100%", height: "100%", objectFit: "cover", transform: "scaleX(-1)" }} />
                  <svg
                    viewBox="0 0 400 300"
                    preserveAspectRatio="xMidYMid slice"
                    style={{ position: "absolute", inset: 0, width: "100%", height: "100%", pointerEvents: "none" }}
                    aria-hidden="true"
                  >
                    <defs>
                      <mask id="vv-reg-oval-mask">
                        <rect width="400" height="300" fill="white" />
                        <ellipse cx="200" cy="150" rx="84" ry="116" fill="black" />
                      </mask>
                    </defs>
                    <rect width="400" height="300" fill="rgba(0, 0, 0, 0.55)" mask="url(#vv-reg-oval-mask)" />
                    <ellipse cx="200" cy="150" rx="84" ry="116" fill="none" stroke="rgba(255,255,255,0.28)" strokeWidth="3" />
                    <ellipse
                      cx="200"
                      cy="150"
                      rx="84"
                      ry="116"
                      fill="none"
                      stroke={faceState.phase === "HOLDING" ? "#16A34A" : faceState.phase === "FAILED" ? "#DC2626" : "#60A5FA"}
                      strokeWidth="3"
                      pathLength={100}
                      strokeDasharray="100"
                      strokeDashoffset={100 - (faceState.holdProgress || 0)}
                      strokeLinecap="round"
                      transform="rotate(-90 200 150)"
                    />
                  </svg>
                </div>
                <div role="status" aria-live="polite" style={{ fontSize: "var(--text-sm)", fontWeight: 600 }}>
                  {faceState.phase !== "IDLE" && (
                    <span>
                      {t(`pose_${faceState.poses[faceState.stepIdx] || "center"}`)}: {poseHint || faceState.message}
                    </span>
                  )}
                </div>
                <div style={{ display: "flex", gap: "var(--space-2)", flexWrap: "wrap" }}>
                  {faceState.poses.map((p) => {
                    const done = faceState.captured.some((c) => c.pose === p);
                    return (
                      <Badge key={p} variant={done ? "success" : "neutral"} icon={done ? <Check size={12} /> : undefined}>
                        {p.toUpperCase()}
                      </Badge>
                    );
                  })}
                </div>
                {faceState.phase === "FAILED" && <Alert variant="error">{faceState.message}</Alert>}
                {stepError && <Alert variant="error">{stepError}</Alert>}
                <div>
                  <Button variant="secondary" onClick={() => setStep(1)}>{t("register.backBtn")}</Button>
                </div>
              </div>
            )}

            {step === 3 && (
              <div style={{ display: "grid", gap: "var(--space-4)" }}>
                <Input
                  label={t("pin.label")}
                  type="password"
                  inputMode="numeric"
                  maxLength={4}
                  autoComplete="new-password"
                  prefixIcon={<Lock size={16} strokeWidth={1.75} />}
                  helperText={t("pin.helper")}
                  value={pin}
                  onChange={(e) => setPin(e.target.value.replace(/\D/g, "").slice(0, 4))}
                  placeholder="••••"
                />
                <Input
                  label={t("pin.confirmLabel")}
                  type="password"
                  inputMode="numeric"
                  maxLength={4}
                  autoComplete="new-password"
                  prefixIcon={<Lock size={16} strokeWidth={1.75} />}
                  value={pinConfirm}
                  onChange={(e) => setPinConfirm(e.target.value.replace(/\D/g, "").slice(0, 4))}
                  placeholder="••••"
                />
                {stepError && <Alert variant="error">{stepError}</Alert>}
                <div style={{ display: "flex", justifyContent: "space-between", gap: "var(--space-3)" }}>
                  <Button variant="secondary" onClick={() => setStep(2)}>{t("register.backBtn")}</Button>
                  <Button onClick={submitVoterRegistration} loading={busy}>{t("register.submitRegBtn")}</Button>
                </div>
              </div>
            )}

            {step === 4 && (
              <div style={{ display: "grid", gap: "var(--space-4)" }}>
                <Alert variant="success">{t("register.successTitle")}</Alert>
                <CopyField label={t("register.voterIdLabel")} value={generatedVoterId} />
                <p style={{ margin: 0, fontWeight: 600 }}>{t("register.saveVoterIdNote")}</p>
                <div>
                  <Button onClick={() => navigate("/voter")}>{t("register.goToLoginBtn")}</Button>
                </div>
              </div>
            )}
          </Card>
        </>
      ) : (
        <Card title={t("register.adminTab")}>
          {adminSubmitted ? (
            <div style={{ display: "grid", gap: "var(--space-4)" }}>
              <Alert variant="success">{t("register.adminPendingNotice")}</Alert>
              <div>
                <Button variant="secondary" onClick={() => navigate("/admin/login")}>
                  {t("adminLoginTitle")}
                </Button>
              </div>
            </div>
          ) : (
          <div style={{ display: "grid", gap: "var(--space-4)" }}>
            <Input
              label={t("register.adminUsernameLabel")}
              prefixIcon={<User size={16} strokeWidth={1.75} />}
              value={adminUser}
              onChange={(e) => setAdminUser(e.target.value)}
              placeholder={t("register.adminUsernamePlaceholder")}
            />
            <Input
              label={t("register.fullNameLabel")}
              value={adminName}
              onChange={(e) => setAdminName(e.target.value)}
              placeholder={t("register.fullNamePlaceholder")}
            />
            <Input
              label={t("register.aadhaarLabel")}
              inputMode="numeric"
              maxLength={14}
              value={adminAadhaar}
              onChange={(e) => setAdminAadhaar(formatAadhaar(e.target.value))}
              placeholder={t("register.aadhaarPlaceholder")}
            />
            <div>
              <Input
                label={t("register.adminPasswordLabel")}
                type="password"
                autoComplete="new-password"
                prefixIcon={<Lock size={16} strokeWidth={1.75} />}
                value={adminPwd}
                onChange={(e) => setAdminPwd(e.target.value)}
                placeholder="••••••••••••"
              />
              {adminPwd && (
                <div style={{ marginTop: "var(--space-2)", display: "flex", alignItems: "center", gap: "var(--space-2)", fontSize: "var(--text-xs)" }}>
                  <span>{t("register.passwordStrength")}:</span>
                  <Badge variant={strength === "strong" ? "success" : strength === "fair" ? "warning" : "danger"}>
                    {t(`register.strength${strength[0].toUpperCase()}${strength.slice(1)}`)}
                  </Badge>
                </div>
              )}
            </div>
            <Input
              label={t("register.adminPasswordConfirmLabel")}
              type="password"
              autoComplete="new-password"
              prefixIcon={<Lock size={16} strokeWidth={1.75} />}
              value={adminPwdConfirm}
              onChange={(e) => setAdminPwdConfirm(e.target.value)}
              placeholder="••••••••••••"
            />
            <div style={{ display: "flex", gap: "var(--space-3)", flexWrap: "wrap", alignItems: "flex-end" }}>
              <div style={{ flex: 1, minWidth: 220 }}>
                <Input
                  label={t("register.channelEmail")}
                  prefixIcon={<Mail size={16} strokeWidth={1.75} />}
                  value={adminEmail}
                  onChange={(e) => setAdminEmail(e.target.value)}
                  placeholder={t("register.emailPlaceholder")}
                />
              </div>
              <Button variant="secondary" onClick={sendAdminRegOtp} loading={busy}>
                {t("register.sendOtpBtn")}
              </Button>
            </div>
            {adminOtpSent && (
              <OtpInput idPrefix="areg-otp" label={t("register.otpLabel")} value={adminOtp} onChange={setAdminOtp} />
            )}
            {adminStatus && <Alert variant={adminStatus.variant}>{adminStatus.text}</Alert>}
            <div>
              <Button onClick={submitAdminRegistration} loading={busy} disabled={!adminOtpSent || adminOtp.length !== 6}>
                <ShieldCheck size={16} strokeWidth={1.75} />
                <span>{t("register.adminSubmitBtn")}</span>
              </Button>
            </div>
          </div>
          )}
        </Card>
      )}
    </div>
  );
}
