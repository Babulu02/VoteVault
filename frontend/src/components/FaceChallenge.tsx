import { useCallback, useEffect, useReducer, useRef, useState } from "react";
import { AlertCircle, AlertTriangle, Check, CheckCircle2, ChevronLeft, ChevronRight, Lock, Mail, ScanFace, Smartphone, User } from "lucide-react";
import { useTranslation } from "react-i18next";
import {
  CAPTURED_CONFIRM_MS,
  faceReducer,
  HOLD_DURATION_MS,
  initialFaceState,
  POSE_TIMEOUT_MS,
  Pose,
  validateVoterInputs,
} from "./faceMachine";
import { useConfig } from "../context/ConfigContext";
import { useOptionalSession } from "../context/SessionContext";
import { Alert, Badge, Button, Card, Input } from "./ui";

const API_BASE = import.meta.env.VITE_API_BASE_URL || "http://127.0.0.1:8000";
const POLL_MS = 180;

interface PreviewState {
  face_count: number;
  yaw_deg: number | null;
  pitch_deg: number | null;
  roll_deg: number | null;
  detected_pose: string | null;
  quality_ok: boolean;
  quality_reason?: string;
  position_ok: boolean;
  position_hint: string;
  oval_width_ratio: number | null;
  width: number;
  height: number;
  blur_score: number;
  brightness: number;
  hint: string;
}

export interface FaceChallengeProps {
  initialVoterId?: string;
  initialMode?: "enroll" | "verify";
  electionId?: number;
  lockToVerify?: boolean;
  onContinue?: (voterId: string, mode: "enroll" | "verify") => void;
  onStepUpSuccess?: (faceToken: string, voterId: string) => void;
  onUseOtpFallback?: (voterId: string) => void;
}

type RingStatus = "neutral" | "warning" | "success" | "danger";

const RING_CSS_VAR: Record<RingStatus, string> = {
  neutral: "var(--text-muted)",
  warning: "var(--warning)",
  success: "var(--success)",
  danger: "var(--danger)",
};

function getRingStatus(preview: PreviewState | null, targetPose: Pose): RingStatus {
  if (!preview || preview.face_count === 0) return "neutral";
  if (preview.face_count > 1 || !preview.quality_ok || preview.detected_pose === "unreliable") {
    return "danger";
  }
  if (preview.position_ok && preview.detected_pose === targetPose) {
    return "success";
  }
  return "warning";
}

export default function FaceChallenge({
  initialVoterId = "",
  initialMode = "enroll",
  electionId,
  lockToVerify = false,
  onContinue,
  onStepUpSuccess,
  onUseOtpFallback,
}: FaceChallengeProps) {
  const { t, i18n } = useTranslation();
  const { devMode } = useConfig();
  const sessionCtx = useOptionalSession();
  const inMemoryToken = sessionCtx?.inMemoryToken ?? null;
  const [state, dispatch] = useReducer(faceReducer, undefined, () => ({
    ...initialFaceState(),
    mode: initialMode,
  }));

  const videoRef = useRef<HTMLVideoElement | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const holdStartRef = useRef<number | null>(null);
  const burstRef = useRef<string[]>([]);
  const inFlightRef = useRef<boolean>(false);
  const submittedRef = useRef<boolean>(false);

  const [voterId, setVoterId] = useState(initialVoterId);
  const [email, setEmail] = useState("");
  const [phone, setPhone] = useState("");
  const [pin, setPin] = useState("");
  const [pinConfirm, setPinConfirm] = useState("");
  const [validationError, setValidationError] = useState("");
  const [preview, setPreview] = useState<PreviewState | null>(null);
  const [showDebug, setShowDebug] = useState(false);

  const stopCameraTracks = useCallback(() => {
    if (streamRef.current) {
      streamRef.current.getTracks().forEach((track) => track.stop());
      streamRef.current = null;
    }
    if (videoRef.current) {
      videoRef.current.srcObject = null;
    }
    holdStartRef.current = null;
    burstRef.current = [];
  }, []);

  useEffect(() => {
    if (state.phase === "IDLE" || state.phase === "SUCCESS" || state.phase === "FAILED") {
      stopCameraTracks();
    }
  }, [state.phase, stopCameraTracks]);

  useEffect(() => {
    return () => stopCameraTracks();
  }, [stopCameraTracks]);

  async function handleStart(targetMode: "enroll" | "verify") {
    if (state.phase === "CAMERA_STARTING" || state.phase === "SUBMITTING") return;

    if (targetMode === "enroll") {
      const check = validateVoterInputs(voterId, email, phone);
      if (!check.ok) {
        setValidationError(t(check.errorKey || "invalidVoterId"));
        return;
      }
      if (!/^\d{4}$/.test(pin) || pin === "0000" || pin === "1234" || /^(\d)\1{3}$/.test(pin)) {
        setValidationError(t("pin.invalid"));
        return;
      }
      if (pin !== pinConfirm) {
        setValidationError(t("pin.mismatch"));
        return;
      }
    } else if (voterId.trim().length < 3) {
      setValidationError(t("invalidVoterId"));
      return;
    }
    setValidationError("");
    setPreview(null);
    submittedRef.current = false;

    dispatch({ type: "SET_MODE", mode: targetMode });
    dispatch({ type: "START_CAMERA" });

    try {
      let poses: Pose[] = ["center", "left", "right"];
      let nonce: string | null = null;

      if (targetMode === "verify") {
        const res = await fetch(`${API_BASE}/api/face/challenge`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ voter_id: voterId.trim() }),
        });
        const data = await res.json();
        if (!res.ok) {
          dispatch({
            type: "SUBMIT_ERROR",
            message: t("challengeError", { message: data.detail || `HTTP ${res.status}` }),
            faceLocked: res.status === 423,
          });
          return;
        }
        poses = data.poses;
        nonce = data.nonce;
      }

      const stream = await navigator.mediaDevices.getUserMedia({
        video: { width: { ideal: 640, min: 640 }, height: { ideal: 480, min: 480 } },
      });
      streamRef.current = stream;
      if (videoRef.current) {
        videoRef.current.srcObject = stream;
      }
      dispatch({ type: "CAMERA_READY", poses, nonce });
    } catch (err) {
      dispatch({
        type: "SUBMIT_ERROR",
        message: t("cameraError", { message: err instanceof Error ? err.message : String(err) }),
      });
    }
  }

  useEffect(() => {
    if (state.phase !== "POSITIONING" && state.phase !== "HOLDING") return;
    const poseName = state.poses[state.stepIdx];
    const timer = window.setTimeout(() => {
      dispatch({
        type: "POSE_TIMEOUT",
        message: t("poseTimeout", { pose: poseName }),
      });
    }, POSE_TIMEOUT_MS);
    return () => window.clearTimeout(timer);
  }, [state.phase, state.stepIdx, state.poses, t]);

  useEffect(() => {
    if (state.phase !== "CAPTURED") return;
    const timer = window.setTimeout(() => {
      dispatch({ type: "NEXT_POSE" });
    }, CAPTURED_CONFIRM_MS);
    return () => window.clearTimeout(timer);
  }, [state.phase]);

  useEffect(() => {
    if (state.phase !== "SUBMITTING" || submittedRef.current) return;
    submittedRef.current = true;

    (async () => {
      try {
        if (state.mode === "enroll") {
          const frames: Record<string, string[]> = {};
          state.captured.forEach((item) => {
            frames[item.pose] = item.images;
          });
          const res = await fetch(`${API_BASE}/api/face/enroll`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
              voter_id: voterId.trim(),
              email: email.trim(),
              phone: phone.trim(),
              language: i18n.language,
              pin,
              pin_confirm: pinConfirm,
              frames,
            }),
          });
          const data = await res.json();
          if (res.ok) {
            dispatch({
              type: "SUBMIT_SUCCESS",
              message: t("enrolledSuccess", { commitment: data.voter_commitment }),
            });
          } else {
            dispatch({
              type: "SUBMIT_ERROR",
              message: t("errorPrefix", { message: data.detail || "Enrollment failed" }),
            });
          }
        } else if (state.nonce) {
          const headers: Record<string, string> = { "Content-Type": "application/json" };
          if (inMemoryToken) {
            headers["Authorization"] = `Bearer ${inMemoryToken}`;
          }
          const res = await fetch(`${API_BASE}/api/face/verify`, {
            method: "POST",
            credentials: "include",
            headers,
            body: JSON.stringify({
              voter_id: voterId.trim(),
              nonce: state.nonce,
              frames: state.captured,
              ...(electionId ? { election_id: electionId } : {}),
            }),
          });
          const data = await res.json();
          if (data.verified) {
            dispatch({
              type: "SUBMIT_SUCCESS",
              message: t("verifiedSuccess", { similarities: JSON.stringify(data.similarities) }),
            });
            if (data.face_token && onStepUpSuccess) {
              onStepUpSuccess(data.face_token, voterId.trim());
            }
          } else {
            dispatch({
              type: "SUBMIT_ERROR",
              message: t("verifyFailed", { reason: data.reason, attempts: data.failed_attempts }),
              faceLocked: Boolean(data.fallback_required || data.otp_fallback_triggered || data.face_locked),
            });
          }
        }
      } catch (err) {
        dispatch({
          type: "SUBMIT_ERROR",
          message: t("errorPrefix", { message: err instanceof Error ? err.message : String(err) }),
        });
      }
    })();
  }, [state.phase, state.mode, state.captured, state.nonce, voterId, email, phone, pin, pinConfirm, i18n.language, t]);

  useEffect(() => {
    if (state.phase !== "POSITIONING" && state.phase !== "HOLDING") return;

    let cancelled = false;
    const currentPose = state.poses[state.stepIdx];
    const controller = new AbortController();

    const tick = async () => {
      if (cancelled || document.hidden || inFlightRef.current) return;
      if (!videoRef.current || videoRef.current.videoWidth === 0) return;

      const canvas = document.createElement("canvas");
      canvas.width = videoRef.current.videoWidth;
      canvas.height = videoRef.current.videoHeight;
      const ctx = canvas.getContext("2d");
      if (!ctx) return;

      // Preview is CSS-mirrored (scaleX(-1)); canvas captures UNMIRRORED frames
      // so the server's yaw sign convention (+left / -right) remains consistent.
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
        const st: PreviewState = await res.json();
        setPreview(st);

        if (st.quality_ok && st.position_ok && st.detected_pose === currentPose) {
          const now = performance.now();
          if (holdStartRef.current === null) {
            holdStartRef.current = now;
            dispatch({ type: "POSE_ALIGNED" });
          }
          burstRef.current = [...burstRef.current.slice(-4), image];
          const elapsed = now - holdStartRef.current;
          const pct = Math.min(100, Math.round((elapsed / HOLD_DURATION_MS) * 100));
          dispatch({ type: "HOLD_TICK", progress: pct });

          if (elapsed >= HOLD_DURATION_MS && burstRef.current.length >= 3) {
            const poseBurst = burstRef.current.slice(0, 5);
            holdStartRef.current = null;
            burstRef.current = [];
            dispatch({
              type: "POSE_CAPTURED",
              images: poseBurst,
              message: t("poseCaptured", { pose: currentPose }),
            });
          }
        } else if (holdStartRef.current !== null) {
          holdStartRef.current = null;
          burstRef.current = [];
          dispatch({ type: "POSE_LOST" });
        }
      } catch {
        // Ignore aborted or transient polling errors
      } finally {
        inFlightRef.current = false;
      }
    };

    const intervalId = window.setInterval(tick, POLL_MS);
    const onVisChange = () => {
      if (document.hidden) {
        cancelled = true;
        controller.abort();
        window.clearInterval(intervalId);
      }
    };
    document.addEventListener("visibilitychange", onVisChange);

    return () => {
      cancelled = true;
      controller.abort();
      window.clearInterval(intervalId);
      document.removeEventListener("visibilitychange", onVisChange);
    };
  }, [state.phase, state.poses, state.stepIdx, t]);

  const isBusy = state.phase === "CAMERA_STARTING" || state.phase === "SUBMITTING";
  const isActive =
    state.phase === "POSITIONING" || state.phase === "HOLDING" || state.phase === "CAPTURED";
  const currentPose = state.poses[state.stepIdx] || "center";
  const ringStatus = state.phase === "CAPTURED" ? "success" : getRingStatus(preview, currentPose);
  const ringColor = RING_CSS_VAR[ringStatus];

  const StateIcon =
    ringStatus === "success"
      ? CheckCircle2
      : ringStatus === "danger"
      ? AlertCircle
      : ringStatus === "warning"
      ? AlertTriangle
      : ScanFace;

  const liveInstruction =
    state.phase === "CAPTURED"
      ? state.message
      : state.phase === "SUBMITTING"
      ? t("submitting")
      : preview
      ? preview.hint
      : t("autoCaptureReady");

  return (
    <Card
      title={t("faceAuthTitle")}
      headerRight={
        devMode ? (
          <span data-testid="face-phase" style={{ fontSize: "var(--text-xs)", color: "var(--text-muted)", fontFamily: "var(--font-mono)" }}>
            {t("phaseLabel")}: {state.phase}
          </span>
        ) : undefined
      }
    >
      {!lockToVerify && (
        <div style={{ display: "grid", gap: "var(--space-3)", gridTemplateColumns: "repeat(auto-fit, minmax(200px, 1fr))", marginBottom: "var(--space-4)" }}>
        <Input
          label={t("voterIdLabel")}
          prefixIcon={<User size={16} strokeWidth={1.75} />}
          value={voterId}
          disabled={isBusy || isActive}
          onChange={(e) => setVoterId(e.target.value)}
          placeholder="e.g. ABC123"
        />
        <Input
          label={t("emailLabel")}
          prefixIcon={<Mail size={16} strokeWidth={1.75} />}
          value={email}
          disabled={isBusy || isActive}
          onChange={(e) => setEmail(e.target.value)}
          placeholder="name@example.com"
        />
        <Input
          label={t("phoneLabel")}
          prefixIcon={<Smartphone size={16} strokeWidth={1.75} />}
          helperText={t("phoneE164Hint")}
          value={phone}
          disabled={isBusy || isActive}
          onChange={(e) => setPhone(e.target.value)}
          placeholder="+919876543210"
        />
        {initialMode === "enroll" && (
          <>
            <Input
              label={t("pin.label")}
              type="password"
              inputMode="numeric"
              maxLength={4}
              autoComplete="new-password"
              prefixIcon={<Lock size={16} strokeWidth={1.75} />}
              helperText={t("pin.helper")}
              value={pin}
              disabled={isBusy || isActive}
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
              disabled={isBusy || isActive}
              onChange={(e) => setPinConfirm(e.target.value.replace(/\D/g, "").slice(0, 4))}
              placeholder="••••"
            />
          </>
        )}
        </div>
      )}

      <div style={{ display: "flex", gap: "var(--space-2)", flexWrap: "wrap", alignItems: "center", marginBottom: "var(--space-4)" }}>
        {!lockToVerify && (
          <Button
            variant={initialMode === "enroll" ? "primary" : "secondary"}
            onClick={() => handleStart("enroll")}
            disabled={isBusy || isActive}
            loading={isBusy && state.mode === "enroll"}
          >
            {t("enrollMode")}
          </Button>
        )}
        <Button
          variant={initialMode === "verify" ? "primary" : "secondary"}
          onClick={() => handleStart("verify")}
          disabled={isBusy || isActive}
          loading={isBusy && state.mode === "verify"}
        >
          {t("verifyMode")}
        </Button>
        {isActive && (
          <Button variant="danger" onClick={() => dispatch({ type: "STOP" })}>
            {t("stopCamera")}
          </Button>
        )}
        {devMode && (
          <label style={{ fontSize: "var(--text-sm)", display: "inline-flex", alignItems: "center", gap: "var(--space-2)", minHeight: 44, marginLeft: "auto" }}>
            <input type="checkbox" checked={showDebug} onChange={(e) => setShowDebug(e.target.checked)} />
            <span>Debug Overlay</span>
          </label>
        )}
      </div>

      {validationError && (
        <Alert variant="error" style={{ marginBottom: "var(--space-4)" }}>
          {validationError}
        </Alert>
      )}

      {(state.phase === "CAMERA_STARTING" || isActive || state.phase === "SUBMITTING") && (
        <div style={{ display: "flex", flexDirection: "column", alignItems: "center", gap: "var(--space-4)" }}>
          <div className="vv-video-frame">
            <video
              ref={videoRef}
              autoPlay
              playsInline
              muted
              style={{
                width: "100%",
                height: "100%",
                objectFit: "cover",
                transform: "scaleX(-1)",
              }}
            />

            <svg
              viewBox="0 0 400 300"
              preserveAspectRatio="xMidYMid slice"
              style={{ position: "absolute", inset: 0, width: "100%", height: "100%", pointerEvents: "none" }}
              aria-hidden="true"
            >
              <defs>
                <mask id="vv-oval-mask">
                  <rect width="400" height="300" fill="white" />
                  <ellipse cx="200" cy="150" rx="84" ry="116" fill="black" />
                </mask>
              </defs>
              <rect width="400" height="300" fill="rgba(0, 0, 0, 0.55)" mask="url(#vv-oval-mask)" />
              <ellipse cx="200" cy="150" rx="84" ry="116" fill="none" stroke="rgba(255,255,255,0.28)" strokeWidth="3" />
              <ellipse
                data-testid="oval-progress-ring"
                data-ring-status={ringStatus}
                cx="200"
                cy="150"
                rx="84"
                ry="116"
                fill="none"
                stroke={ringColor}
                strokeWidth="3"
                pathLength={100}
                strokeDasharray="100"
                strokeDashoffset={100 - state.holdProgress}
                strokeLinecap="round"
                transform="rotate(-90 200 150)"
              />
            </svg>

            {showDebug && preview && (
              <div
                style={{
                  position: "absolute",
                  top: 8,
                  left: 8,
                  background: "rgba(11, 16, 32, 0.85)",
                  color: "#E8ECF6",
                  padding: "var(--space-2)",
                  borderRadius: "var(--radius-control)",
                  fontSize: "var(--text-xs)",
                  fontFamily: "var(--font-mono)",
                }}
              >
                <div>Pose: {preview.detected_pose ?? "none"} | Faces: {preview.face_count}</div>
                <div>Yaw: {preview.yaw_deg ?? "-"}° | Pitch: {preview.pitch_deg ?? "-"}° | Roll: {preview.roll_deg ?? "-"}°</div>
                <div>OvalW: {preview.oval_width_ratio ?? "-"} | Blur: {preview.blur_score}</div>
              </div>
            )}
          </div>

          {/* Direction hint pill with aria-live="polite" */}
          <div
            aria-live="polite"
            role="status"
            style={{
              display: "inline-flex",
              alignItems: "center",
              gap: "var(--space-2)",
              padding: "var(--space-2) var(--space-4)",
              borderRadius: "var(--radius-pill)",
              border: `1px solid ${ringColor}`,
              background: "var(--surface-2)",
              fontSize: "var(--text-sm)",
              fontWeight: 600,
            }}
          >
            {currentPose === "left" && (
              <ChevronLeft size={18} strokeWidth={1.75} className="vv-arrow-left" style={{ color: "var(--primary)" }} aria-hidden="true" />
            )}
            <StateIcon size={18} strokeWidth={1.75} style={{ color: ringColor }} aria-hidden="true" />
            <span>
              {t(`pose_${currentPose}`)}: {liveInstruction}
            </span>
            {currentPose === "right" && (
              <ChevronRight size={18} strokeWidth={1.75} className="vv-arrow-right" style={{ color: "var(--primary)" }} aria-hidden="true" />
            )}
          </div>

          {/* 3 pose chips under video */}
          <div style={{ display: "flex", gap: "var(--space-2)", flexWrap: "wrap" }} aria-label="Pose steps">
            {state.poses.map((p, idx) => {
              const isDone = state.captured.some((c) => c.pose === p);
              const isCurrent = idx === state.stepIdx && !isDone;
              return (
                <Badge
                  key={p}
                  variant={isDone ? "success" : isCurrent ? "info" : "neutral"}
                  icon={isDone ? <Check size={12} strokeWidth={1.75} /> : undefined}
                >
                  {p.toUpperCase()}
                </Badge>
              );
            })}
          </div>
        </div>
      )}

      {(state.phase === "SUCCESS" || state.phase === "FAILED") && (
        <div data-testid="face-result-card" aria-live="polite" style={{ marginTop: "var(--space-4)" }}>
          <Alert variant={state.phase === "SUCCESS" ? "success" : "error"}>{state.message}</Alert>
          {state.faceLocked && (
            <Alert variant="warning" style={{ marginTop: "var(--space-2)" }}>
              {t("fallbackNotice")}
            </Alert>
          )}
          <div style={{ display: "flex", gap: "var(--space-3)", marginTop: "var(--space-4)", flexWrap: "wrap" }}>
            <Button variant="secondary" onClick={() => dispatch({ type: "RETRY" })}>
              {t("retryBtn")}
            </Button>
            {state.faceLocked && onUseOtpFallback && (
              <Button onClick={() => onUseOtpFallback(voterId.trim())}>{t("useOtpFallbackBtn")}</Button>
            )}
            {state.phase === "SUCCESS" && (
              <Button onClick={() => onContinue?.(voterId.trim(), state.mode)}>{t("continueBtn")}</Button>
            )}
          </div>
        </div>
      )}
    </Card>
  );
}
