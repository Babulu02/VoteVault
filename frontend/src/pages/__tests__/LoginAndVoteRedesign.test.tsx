import { describe, expect, it, vi, beforeEach, afterEach } from "vitest";
import { render, screen, cleanup, fireEvent, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import "../../i18n/config";
import { ConfigProvider } from "../../context/ConfigContext";
import { SessionProvider } from "../../context/SessionContext";
import VoterFlowPage from "../VoterFlowPage";
import FaceChallenge from "../../components/FaceChallenge";
import BallotCast from "../../components/BallotCast";

describe("Voter Login & Step-Up Vote Redesign", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });
  afterEach(() => {
    cleanup();
  });

  it("login page renders Voter ID only: no camera, no enroll button, no email/mobile inputs", () => {
    render(
      <MemoryRouter>
        <ConfigProvider>
          <SessionProvider>
            <VoterFlowPage />
          </SessionProvider>
        </ConfigProvider>
      </MemoryRouter>
    );

    expect(screen.getByPlaceholderText("e.g. ABC123")).toBeTruthy();
    expect(screen.queryByPlaceholderText("name@example.com")).toBeNull();
    expect(screen.queryByPlaceholderText("+919876543210")).toBeNull();
    expect(screen.queryByRole("button", { name: /enroll/i })).toBeNull();
    expect(screen.queryByRole("button", { name: /verify with challenge/i })).toBeNull();
    expect(document.querySelector("video")).toBeNull();
  });

  it("hides Debug Overlay and State label when DEV_MODE is false", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue({
      ok: true,
      json: async () => ({
        contractAddress: "0x5FbDB2315678afecb367f032d93F642f64180aa3",
        chainId: 31337,
        networkName: "Hardhat Local",
        rpcUrl: "http://127.0.0.1:8545",
        abiVersion: "2.0.0",
        devMode: false,
        voteSubmission: "metamask",
        pinEnabled: true,
      }),
    } as Response);

    render(
      <MemoryRouter>
        <ConfigProvider>
          <SessionProvider>
            <FaceChallenge initialMode="verify" lockToVerify />
          </SessionProvider>
        </ConfigProvider>
      </MemoryRouter>
    );

    await waitFor(() => {
      expect(screen.queryByText(/Debug Overlay/i)).toBeNull();
      expect(screen.queryByTestId("face-phase")).toBeNull();
    });
  });

  it("vote flow shows Face check before PIN when confirming a candidate", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = String(input);
      if (url.includes("/api/config")) {
        return {
          ok: true,
          json: async () => ({
            contractAddress: "0x5FbDB2315678afecb367f032d93F642f64180aa3",
            chainId: 31337,
            networkName: "Hardhat Local",
            rpcUrl: "http://127.0.0.1:8545",
            abiVersion: "2.0.0",
            devMode: false,
            voteSubmission: "metamask",
            pinEnabled: true,
          }),
        } as Response;
      }
      if (url.includes("/api/election/list")) {
        return {
          ok: true,
          json: async () => [
            {
              id: 1,
              onchain_id: 1,
              title: "General Election",
              state: "Open",
              end_time: new Date(Date.now() + 300_000).toISOString(),
              positions: [{ id: 1, onchain_position_id: 1, name: "President", candidates: ["Alice", "Bob"] }],
            },
          ],
        } as Response;
      }
      return { ok: true, json: async () => ({ positions: [] }) } as Response;
    });

    render(
      <MemoryRouter>
        <ConfigProvider>
          <SessionProvider>
            <BallotCast contractAddress="0x5FbDB2315678afecb367f032d93F642f64180aa3" />
          </SessionProvider>
        </ConfigProvider>
      </MemoryRouter>
    );

    const aliceRadio = await screen.findByLabelText(/Alice/);
    fireEvent.click(aliceRadio);
    fireEvent.click(screen.getByRole("button", { name: /Encrypt \(Paillier\) & Cast Vote/i }));

    await waitFor(() => {
      expect(screen.getByText(/Confirm Your Selection/i)).toBeTruthy();
      expect(screen.getByRole("button", { name: /Verify with Random Challenge/i })).toBeTruthy();
      expect(screen.queryByLabelText(/Enter your 4-digit voting PIN/i)).toBeNull();
    });
  });
});
