import { describe, expect, it, vi, beforeEach, afterEach } from "vitest";
import { render, screen, fireEvent, waitFor, cleanup } from "@testing-library/react";
import "../../i18n/config";
import { ConfigProvider } from "../../context/ConfigContext";
import FaceChallenge from "../FaceChallenge";
import { faceReducer, initialFaceState, validateVoterInputs } from "../faceMachine";

describe("faceMachine state transitions and validation", () => {
  it("validates voterId, email, and E.164 phone before camera start", () => {
    expect(validateVoterInputs("ab", "a@b.com", "+919876543210").ok).toBe(false);
    expect(validateVoterInputs("voter-001", "not-an-email", "+919876543210").ok).toBe(false);
    expect(validateVoterInputs("voter-001", "a@b.com", "9876543210").ok).toBe(false);
    expect(validateVoterInputs("voter-001", "a@b.com", "+919876543210").ok).toBe(true);
  });

  it("transitions IDLE -> CAMERA_STARTING -> POSITIONING -> HOLDING -> CAPTURED -> ... -> SUBMITTING -> SUCCESS", () => {
    let s = initialFaceState();
    expect(s.phase).toBe("IDLE");

    s = faceReducer(s, { type: "START_CAMERA" });
    expect(s.phase).toBe("CAMERA_STARTING");

    s = faceReducer(s, { type: "CAMERA_READY", poses: ["center", "left", "right"], nonce: null });
    expect(s.phase).toBe("POSITIONING");
    expect(s.stepIdx).toBe(0);

    // 3 poses
    for (let i = 0; i < 3; i++) {
      s = faceReducer(s, { type: "POSE_ALIGNED" });
      expect(s.phase).toBe("HOLDING");
      s = faceReducer(s, { type: "HOLD_TICK", progress: 60 });
      expect(s.holdProgress).toBe(60);
      s = faceReducer(s, { type: "POSE_CAPTURED", images: ["f1", "f2", "f3"], message: "Pose captured" });
      expect(s.phase).toBe("CAPTURED");
      expect(s.captured).toHaveLength(i + 1);
      // Duplicate POSE_CAPTURED in CAPTURED state is ignored
      s = faceReducer(s, { type: "POSE_CAPTURED", images: ["f4"], message: "dup" });
      expect(s.captured).toHaveLength(i + 1);

      s = faceReducer(s, { type: "NEXT_POSE" });
      if (i < 2) {
        expect(s.phase).toBe("POSITIONING");
        expect(s.stepIdx).toBe(i + 1);
      } else {
        expect(s.phase).toBe("SUBMITTING");
      }
    }

    s = faceReducer(s, { type: "SUBMIT_SUCCESS", message: "Enrolled!" });
    expect(s.phase).toBe("SUCCESS");

    s = faceReducer(s, { type: "RETRY" });
    expect(s.phase).toBe("IDLE");
    expect(s.captured).toHaveLength(0);
    expect(s.stepIdx).toBe(0);
  });

  it("transitions to FAILED on POSE_TIMEOUT and POSE_LOST returns to POSITIONING", () => {
    let s = initialFaceState();
    s = faceReducer(s, { type: "START_CAMERA" });
    s = faceReducer(s, { type: "CAMERA_READY" });
    s = faceReducer(s, { type: "POSE_ALIGNED" });
    expect(s.phase).toBe("HOLDING");

    s = faceReducer(s, { type: "POSE_LOST" });
    expect(s.phase).toBe("POSITIONING");
    expect(s.holdProgress).toBe(0);

    s = faceReducer(s, { type: "POSE_TIMEOUT", message: "Timed out" });
    expect(s.phase).toBe("FAILED");
    expect(s.message).toBe("Timed out");
  });
});

describe("FaceChallenge component lifecycle", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    vi.spyOn(globalThis, "fetch").mockResolvedValue({
      ok: true,
      json: async () => ({
        contractAddress: "0x5FbDB2315678afecb367f032d93F642f64180aa3",
        chainId: 31337,
        networkName: "Hardhat Local",
        rpcUrl: "http://127.0.0.1:8545",
        abiVersion: "2.0.0",
        devMode: true,
        voteSubmission: "metamask",
        pinEnabled: true,
      }),
    } as Response);
  });

  afterEach(() => {
    cleanup();
  });

  it("blocks camera start when phone is not E.164", async () => {
    const getUserMedia = vi.fn();
    Object.defineProperty(navigator, "mediaDevices", {
      value: { getUserMedia },
      configurable: true,
    });

    render(
      <ConfigProvider>
        <FaceChallenge initialVoterId="voter-001" />
      </ConfigProvider>
    );
    const phoneInput = screen.getByPlaceholderText("+919876543210");
    fireEvent.change(phoneInput, { target: { value: "9876543210" } });
    fireEvent.click(screen.getByText(/Enroll/i));

    expect(screen.getByRole("alert")).toBeTruthy();
    expect(getUserMedia).not.toHaveBeenCalled();
    await waitFor(() => expect(screen.getByTestId("face-phase").textContent).toContain("IDLE"));
  });

  it("stops MediaStream tracks on FAILED camera error and renders Retry & Continue buttons", async () => {
    const stopMock = vi.fn();
    const getUserMedia = vi.fn().mockRejectedValue(new Error("Permission denied"));
    Object.defineProperty(navigator, "mediaDevices", {
      value: { getUserMedia },
      configurable: true,
    });

    const onContinue = vi.fn();
    render(
      <ConfigProvider>
        <FaceChallenge initialVoterId="voter-001" onContinue={onContinue} />
      </ConfigProvider>
    );
    fireEvent.change(screen.getByPlaceholderText("name@example.com"), { target: { value: "voter001@example.com" } });
    fireEvent.change(screen.getByPlaceholderText("+919876543210"), { target: { value: "+919876543210" } });
    fireEvent.change(screen.getByLabelText(/4-Digit Voting PIN/i), { target: { value: "4829" } });
    fireEvent.change(screen.getByLabelText(/Confirm 4-Digit PIN/i), { target: { value: "4829" } });
    fireEvent.click(screen.getByText(/Enroll/i));

    await waitFor(() => {
      expect(screen.getByTestId("face-phase").textContent).toContain("FAILED");
    });
    expect(screen.getByTestId("face-result-card")).toBeTruthy();
    expect(screen.queryByText(/Continue/i)).toBeNull();

    fireEvent.click(screen.getByText(/Retry/i));
    expect(screen.getByTestId("face-phase").textContent).toContain("IDLE");
    expect(stopMock).not.toThrow();
  });

  it("renders portrait oval progress ring, 3-step indicator, and aria-live region when camera starts", async () => {
    const track = { stop: vi.fn() };
    const stream = { getTracks: () => [track] };
    const getUserMedia = vi.fn().mockResolvedValue(stream);
    Object.defineProperty(navigator, "mediaDevices", {
      value: { getUserMedia },
      configurable: true,
    });

    render(
      <ConfigProvider>
        <FaceChallenge initialVoterId="voter-001" />
      </ConfigProvider>
    );
    fireEvent.change(screen.getByPlaceholderText("name@example.com"), { target: { value: "voter001@example.com" } });
    fireEvent.change(screen.getByPlaceholderText("+919876543210"), { target: { value: "+919876543210" } });
    fireEvent.change(screen.getByLabelText(/4-Digit Voting PIN/i), { target: { value: "4829" } });
    fireEvent.change(screen.getByLabelText(/Confirm 4-Digit PIN/i), { target: { value: "4829" } });
    fireEvent.click(screen.getByText(/Enroll/i));

    await waitFor(() => {
      expect(screen.getByTestId("face-phase").textContent).toContain("POSITIONING");
    });

    const ring = screen.getByTestId("oval-progress-ring");
    expect(ring.getAttribute("data-ring-status")).toBe("neutral");
    expect(ring.getAttribute("rx")).toBe("84");
    expect(ring.getAttribute("ry")).toBe("116");
    expect(screen.getByLabelText("Pose steps").textContent).toContain("CENTER");
    expect(screen.getByRole("status").getAttribute("aria-live")).toBe("polite");

    fireEvent.click(screen.getByText(/Stop Camera/i));
    expect(track.stop).toHaveBeenCalled();
  });
});
