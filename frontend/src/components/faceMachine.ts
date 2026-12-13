export type Pose = "center" | "left" | "right";

export type FacePhase =
  | "IDLE"
  | "CAMERA_STARTING"
  | "POSITIONING"
  | "HOLDING"
  | "CAPTURED"
  | "SUBMITTING"
  | "SUCCESS"
  | "FAILED";

export interface CapturedPose {
  pose: Pose;
  images: string[];
}

export interface FaceMachineState {
  phase: FacePhase;
  mode: "enroll" | "verify";
  poses: Pose[];
  stepIdx: number;
  nonce: string | null;
  holdProgress: number;
  captured: CapturedPose[];
  message: string;
  faceLocked: boolean;
}

export type FaceAction =
  | { type: "SET_MODE"; mode: "enroll" | "verify" }
  | { type: "START_CAMERA" }
  | { type: "CAMERA_READY"; poses?: Pose[]; nonce?: string | null }
  | { type: "POSE_ALIGNED" }
  | { type: "POSE_LOST" }
  | { type: "HOLD_TICK"; progress: number }
  | { type: "POSE_CAPTURED"; images: string[]; message: string }
  | { type: "NEXT_POSE" }
  | { type: "POSE_TIMEOUT"; message: string }
  | { type: "SUBMIT_SUCCESS"; message: string }
  | { type: "SUBMIT_ERROR"; message: string; faceLocked?: boolean }
  | { type: "RETRY" }
  | { type: "STOP" };

export const POSE_TIMEOUT_MS = 20_000;
export const HOLD_DURATION_MS = 500;
export const CAPTURED_CONFIRM_MS = 700;

export function initialFaceState(): FaceMachineState {
  return {
    phase: "IDLE",
    mode: "enroll",
    poses: ["center", "left", "right"],
    stepIdx: 0,
    nonce: null,
    holdProgress: 0,
    captured: [],
    message: "",
    faceLocked: false,
  };
}

export function validateVoterInputs(
  voterId: string,
  email: string,
  phone: string
): { ok: boolean; errorKey?: string } {
  if (!voterId.trim() || voterId.trim().length < 3) {
    return { ok: false, errorKey: "invalidVoterId" };
  }
  if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email.trim())) {
    return { ok: false, errorKey: "invalidEmail" };
  }
  if (!/^\+[1-9]\d{6,14}$/.test(phone.trim())) {
    return { ok: false, errorKey: "invalidPhoneE164" };
  }
  return { ok: true };
}

export function faceReducer(state: FaceMachineState, action: FaceAction): FaceMachineState {
  switch (action.type) {
    case "SET_MODE":
      if (state.phase === "CAMERA_STARTING" || state.phase === "SUBMITTING") {
        return state;
      }
      return {
        ...initialFaceState(),
        mode: action.mode,
      };

    case "START_CAMERA":
      if (state.phase !== "IDLE" && state.phase !== "FAILED" && state.phase !== "SUCCESS") {
        return state;
      }
      return {
        ...state,
        phase: "CAMERA_STARTING",
        stepIdx: 0,
        holdProgress: 0,
        captured: [],
        message: "",
        faceLocked: false,
      };

    case "CAMERA_READY":
      if (state.phase !== "CAMERA_STARTING") return state;
      return {
        ...state,
        phase: "POSITIONING",
        poses: action.poses ?? ["center", "left", "right"],
        nonce: action.nonce ?? null,
        stepIdx: 0,
        holdProgress: 0,
        captured: [],
      };

    case "POSE_ALIGNED":
      if (state.phase !== "POSITIONING") return state;
      return {
        ...state,
        phase: "HOLDING",
        holdProgress: 0,
      };

    case "POSE_LOST":
      if (state.phase !== "HOLDING") return state;
      return {
        ...state,
        phase: "POSITIONING",
        holdProgress: 0,
      };

    case "HOLD_TICK":
      if (state.phase !== "HOLDING") return state;
      return {
        ...state,
        holdProgress: Math.min(100, Math.max(0, action.progress)),
      };

    case "POSE_CAPTURED": {
      if (state.phase !== "HOLDING" && state.phase !== "POSITIONING") return state;
      const currentPose = state.poses[state.stepIdx];
      // Prevent duplicate capture of the same step
      if (state.captured.some((c) => c.pose === currentPose)) {
        return state;
      }
      return {
        ...state,
        phase: "CAPTURED",
        holdProgress: 100,
        captured: [...state.captured, { pose: currentPose, images: action.images }],
        message: action.message,
      };
    }

    case "NEXT_POSE":
      if (state.phase !== "CAPTURED") return state;
      if (state.stepIdx + 1 < state.poses.length) {
        return {
          ...state,
          phase: "POSITIONING",
          stepIdx: state.stepIdx + 1,
          holdProgress: 0,
          message: "",
        };
      }
      return {
        ...state,
        phase: "SUBMITTING",
        holdProgress: 100,
      };

    case "POSE_TIMEOUT":
      if (state.phase !== "POSITIONING" && state.phase !== "HOLDING") return state;
      return {
        ...state,
        phase: "FAILED",
        holdProgress: 0,
        message: action.message,
      };

    case "SUBMIT_SUCCESS":
      if (state.phase !== "SUBMITTING") return state;
      return {
        ...state,
        phase: "SUCCESS",
        message: action.message,
      };

    case "SUBMIT_ERROR":
      return {
        ...state,
        phase: "FAILED",
        holdProgress: 0,
        faceLocked: Boolean(action.faceLocked),
        message: action.message,
      };

    case "RETRY":
    case "STOP":
      return {
        ...initialFaceState(),
        mode: state.mode,
      };

    default:
      return state;
  }
}
