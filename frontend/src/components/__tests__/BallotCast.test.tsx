import { afterEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import "../../i18n/config";
import { ConfigProvider } from "../../context/ConfigContext";
import { SessionProvider } from "../../context/SessionContext";
import * as web3Service from "../../services/web3";
import BallotCast from "../BallotCast";

vi.mock("../FaceChallenge", () => ({
  default: ({ onStepUpSuccess }: { onStepUpSuccess?: (tok: string, vid: string) => void }) => (
    <button type="button" onClick={() => onStepUpSuccess?.("mock-face-stepup-token", "VOT123")}>
      Complete Face Step-Up
    </button>
  ),
}));

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

describe("BallotCast Phase 4 flow", () => {
  it("does not preselect any candidate, has no editable Voter ID field, and never opens MetaMask if /vote/authorize fails", async () => {
    const ethereumRequest = vi.fn().mockImplementation(async ({ method }) => {
      if (method === "eth_accounts") return ["0x70997970C51812dc3A010C7d01b50e0d17dc79C8"];
      return null;
    });
    Object.defineProperty(window, "ethereum", {
      value: { request: ethereumRequest },
      configurable: true,
    });

    const fetchMock = vi.fn().mockImplementation(async (url: string) => {
      if (url.includes("/api/session/me")) {
        return { ok: true, json: async () => ({ authenticated: true, role: "voter", sub: "ABC123", full_name: "Alice" }) };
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
              end_time: new Date(Date.now() + 120_000).toISOString(),
              positions: [{ id: 1, onchain_position_id: 1, name: "President", candidates: ["Alice", "Bob"], tally_counts: null, tally_hash: null }],
            },
          ],
        };
      }
      if (url.includes("/api/election/my-voted")) {
        return { ok: true, json: async () => ({ voted_positions: {} }) };
      }
      if (url.includes("/api/election/public-key")) {
        return { ok: true, json: async () => ({ n: "3233", g: "3234", n_bits: 12 }) };
      }
      if (url.includes("/vote/authorize")) {
        return { ok: false, json: async () => ({ detail: "Incorrect PIN (2 attempt(s) remaining)" }) };
      }
      return { ok: true, json: async () => ({}) };
    });
    vi.stubGlobal("fetch", fetchMock);

    render(
      <MemoryRouter>
        <SessionProvider>
          <BallotCast contractAddress="0x5FbDB2315678afecb367f032d93F642f64180aa3" />
        </SessionProvider>
      </MemoryRouter>
    );

    await waitFor(() => {
      expect(screen.getByText("General Election")).toBeTruthy();
    });

    // No editable Voter ID field
    expect(screen.queryByLabelText("Voter ID")).toBeNull();

    // No candidate preselected -> Cast button is disabled
    const castBtn = screen.getByRole("button", { name: "Encrypt (Paillier) & Cast Vote" }) as HTMLButtonElement;
    expect(castBtn.disabled).toBe(true);

    // Select Bob -> button enabled -> open modal
    fireEvent.click(screen.getByText("Bob"));
    expect(castBtn.disabled).toBe(false);
    fireEvent.click(castBtn);

    // Enter wrong PIN -> /vote/authorize fails -> MetaMask eth_sendTransaction never called
    fireEvent.click(screen.getByRole("button", { name: "Complete Face Step-Up" }));
    const pinInput = screen.getByLabelText(/Enter your 4-digit voting PIN/i);
    fireEvent.change(pinInput, { target: { value: "9998" } });
    fireEvent.click(screen.getByRole("button", { name: "Encrypt & Submit" }));

    await waitFor(() => {
      expect(screen.getByText(/Incorrect PIN/i)).toBeTruthy();
    });
    expect(ethereumRequest).not.toHaveBeenCalledWith(expect.objectContaining({ method: "eth_sendTransaction" }));
    // No contract-address input exists for voters
    expect(screen.queryByPlaceholderText(/Contract Address/i)).toBeNull();
    expect(screen.queryByLabelText(/Contract Address/i)).toBeNull();
  });

  it("rejects voucher signed for a different contract address and never opens MetaMask", async () => {
    const activeAddr = "0x5FbDB2315678afecb367f032d93F642f64180aa3";
    const otherAddr = "0xe7f1725E7734CE288F8367e1Bb143E90bb3F0512";

    Object.defineProperty(window, "ethereum", {
      value: { request: vi.fn().mockResolvedValue(["0x70997970C51812dc3A010C7d01b50e0d17dc79C8"]) },
      configurable: true,
    });

    const preflightSpy = vi.spyOn(web3Service, "preflightContractCheck");

    vi.stubGlobal(
      "fetch",
      vi.fn().mockImplementation(async (url: string) => {
        if (url.includes("/api/config")) {
          return { ok: true, json: async () => ({ contractAddress: activeAddr, chainId: 31337, networkName: "Hardhat Local", rpcUrl: "http://127.0.0.1:8545", abiVersion: "2.0.0", devMode: false, voteSubmission: "metamask", pinEnabled: true }) };
        }
        if (url.includes("/api/session/me")) {
          return { ok: true, json: async () => ({ authenticated: true, role: "voter", sub: "ABC123", full_name: "Alice" }) };
        }
        if (url.includes("/api/election/list")) {
          return { ok: true, json: async () => [{ id: 1, onchain_id: 1, title: "General Election", state: "Open", end_time: new Date(Date.now() + 120_000).toISOString(), positions: [{ id: 1, onchain_position_id: 1, name: "President", candidates: ["Alice", "Bob"], tally_counts: null, tally_hash: null }] }] };
        }
        if (url.includes("/api/election/my-voted")) return { ok: true, json: async () => ({ voted_positions: {} }) };
        if (url.includes("/api/election/public-key")) return { ok: true, json: async () => ({ n: "3233", g: "3234", n_bits: 12 }) };
        if (url.includes("/vote/authorize")) {
          return { ok: true, json: async () => ({ contractAddress: otherAddr, chainId: 31337, voucher: {}, signature: "0x12" }) };
        }
        return { ok: true, json: async () => ({}) };
      })
    );

    render(
      <MemoryRouter>
        <ConfigProvider>
          <SessionProvider>
            <BallotCast />
          </SessionProvider>
        </ConfigProvider>
      </MemoryRouter>
    );

    await waitFor(() => expect(screen.getByText("General Election")).toBeTruthy());
    fireEvent.click(screen.getByText("Bob"));
    fireEvent.click(screen.getByRole("button", { name: "Encrypt (Paillier) & Cast Vote" }));
    fireEvent.click(screen.getByRole("button", { name: "Complete Face Step-Up" }));
    fireEvent.change(screen.getByLabelText(/Enter your 4-digit voting PIN/i), { target: { value: "4829" } });
    fireEvent.click(screen.getByRole("button", { name: "Encrypt & Submit" }));

    await waitFor(() => {
      expect(screen.getByText(/voucher contract address does not match/i)).toBeTruthy();
    });
    expect(preflightSpy).not.toHaveBeenCalled();
  });

  it("handles wrong-chain and no-code-at-address preflight failures without opening MetaMask", async () => {
    const activeAddr = "0x5FbDB2315678afecb367f032d93F642f64180aa3";
    Object.defineProperty(window, "ethereum", {
      value: { request: vi.fn().mockResolvedValue(["0x70997970C51812dc3A010C7d01b50e0d17dc79C8"]) },
      configurable: true,
    });

    vi.spyOn(web3Service, "preflightContractCheck")
      .mockResolvedValueOnce({ ok: false, code: "WRONG_NETWORK" })
      .mockResolvedValueOnce({ ok: false, code: "NO_CONTRACT_CODE" });

    vi.stubGlobal(
      "fetch",
      vi.fn().mockImplementation(async (url: string) => {
        if (url.includes("/api/config")) {
          return { ok: true, json: async () => ({ contractAddress: activeAddr, chainId: 31337, networkName: "Hardhat Local", rpcUrl: "http://127.0.0.1:8545", abiVersion: "2.0.0", devMode: false, voteSubmission: "metamask", pinEnabled: true }) };
        }
        if (url.includes("/api/session/me")) {
          return { ok: true, json: async () => ({ authenticated: true, role: "voter", sub: "ABC123", full_name: "Alice" }) };
        }
        if (url.includes("/api/election/list")) {
          return { ok: true, json: async () => [{ id: 1, onchain_id: 1, title: "General Election", state: "Open", end_time: new Date(Date.now() + 120_000).toISOString(), positions: [{ id: 1, onchain_position_id: 1, name: "President", candidates: ["Alice", "Bob"], tally_counts: null, tally_hash: null }] }] };
        }
        if (url.includes("/api/election/my-voted")) return { ok: true, json: async () => ({ voted_positions: {} }) };
        if (url.includes("/api/election/public-key")) return { ok: true, json: async () => ({ n: "3233", g: "3234", n_bits: 12 }) };
        if (url.includes("/vote/authorize")) {
          return { ok: true, json: async () => ({ contractAddress: activeAddr, chainId: 31337, voucher: { voterCommitment: "0x" + "a".repeat(64), electionId: 1, positionId: 1, wallet: "0x70997970C51812dc3A010C7d01b50e0d17dc79C8", ciphertextHash: "0x" + "b".repeat(64), nonce: "0x" + "c".repeat(64), expiry: 9999999999 }, signature: "0x12" }) };
        }
        if (url.includes("/ballot/submit-encrypted")) {
          return { ok: true, json: async () => ({ ballot_uuid: "uuid-1", ciphertext_hash: "0x" + "b".repeat(64), offchain_pointer: "local://uuid-1" }) };
        }
        return { ok: true, json: async () => ({}) };
      })
    );

    render(
      <MemoryRouter>
        <ConfigProvider>
          <SessionProvider>
            <BallotCast />
          </SessionProvider>
        </ConfigProvider>
      </MemoryRouter>
    );

    await waitFor(() => expect(screen.getByText("General Election")).toBeTruthy());
    fireEvent.click(screen.getByText("Bob"));
    fireEvent.click(screen.getByRole("button", { name: "Encrypt (Paillier) & Cast Vote" }));
    fireEvent.click(screen.getByRole("button", { name: "Complete Face Step-Up" }));
    fireEvent.change(screen.getByLabelText(/Enter your 4-digit voting PIN/i), { target: { value: "4829" } });
    fireEvent.click(screen.getByRole("button", { name: "Encrypt & Submit" }));

    await waitFor(() => {
      expect(screen.getByText(/switch MetaMask to the Hardhat Local network/i)).toBeTruthy();
      expect(screen.getByRole("button", { name: "Switch to Hardhat Chain" })).toBeTruthy();
    });

    fireEvent.click(screen.getByRole("button", { name: "Retry" }));
    fireEvent.change(screen.getByLabelText(/Enter your 4-digit voting PIN/i), { target: { value: "4829" } });
    fireEvent.click(screen.getByRole("button", { name: "Encrypt & Submit" }));

    await waitFor(() => {
      expect(screen.getByText(/not deployed or unreachable/i)).toBeTruthy();
    });
  });

  it("completes full voucher -> MetaMask castVote -> receipt CopyField & Verify on chain flow", async () => {
    const activeAddr = "0x5FbDB2315678afecb367f032d93F642f64180aa3";
    const receiptHex = "0x" + "d".repeat(64);
    const txHex = "0x" + "e".repeat(64);

    Object.defineProperty(window, "ethereum", {
      value: { request: vi.fn().mockResolvedValue(["0x70997970C51812dc3A010C7d01b50e0d17dc79C8"]) },
      configurable: true,
    });

    const castVoteMock = vi.fn().mockResolvedValue({
      wait: vi.fn().mockResolvedValue({
        hash: txHex,
        logs: [{ topics: ["0x1"], data: "0x" }],
      }),
    });

    vi.spyOn(web3Service, "preflightContractCheck").mockResolvedValue({
      ok: true,
      walletAddress: "0x70997970C51812dc3A010C7d01b50e0d17dc79C8",
      contract: {
        castVote: castVoteMock,
        interface: {
          parseLog: vi.fn().mockReturnValue({ name: "VoteCast", args: { receiptCode: receiptHex } }),
        },
      } as unknown as Awaited<ReturnType<typeof web3Service.getEVotingContract>>,
    });

    vi.spyOn(web3Service, "getReadOnlyEVotingContract").mockReturnValue({
      verifyReceipt: vi.fn().mockResolvedValue({
        exists: true,
        positionId: 1n,
        recordHash: "0x" + "f".repeat(64),
      }),
    } as unknown as ReturnType<typeof web3Service.getReadOnlyEVotingContract>);

    vi.stubGlobal(
      "fetch",
      vi.fn().mockImplementation(async (url: string) => {
        if (url.includes("/api/config")) {
          return { ok: true, json: async () => ({ contractAddress: activeAddr, chainId: 31337, networkName: "Hardhat Local", rpcUrl: "http://127.0.0.1:8545", abiVersion: "2.0.0", devMode: false, voteSubmission: "metamask", pinEnabled: true }) };
        }
        if (url.includes("/api/session/me")) {
          return { ok: true, json: async () => ({ authenticated: true, role: "voter", sub: "ABC123", full_name: "Alice" }) };
        }
        if (url.includes("/api/election/list")) {
          return { ok: true, json: async () => [{ id: 1, onchain_id: 1, title: "General Election", state: "Open", end_time: new Date(Date.now() + 120_000).toISOString(), positions: [{ id: 1, onchain_position_id: 1, name: "President", candidates: ["Alice", "Bob"], tally_counts: null, tally_hash: null }] }] };
        }
        if (url.includes("/api/election/my-voted")) return { ok: true, json: async () => ({ voted_positions: {} }) };
        if (url.includes("/api/election/public-key")) return { ok: true, json: async () => ({ n: "3233", g: "3234", n_bits: 12 }) };
        if (url.includes("/vote/authorize")) {
          return { ok: true, json: async () => ({ contractAddress: activeAddr, chainId: 31337, voucher: { voterCommitment: "0x" + "a".repeat(64), electionId: 1, positionId: 1, wallet: "0x70997970C51812dc3A010C7d01b50e0d17dc79C8", ciphertextHash: "0x" + "b".repeat(64), nonce: "0x" + "c".repeat(64), expiry: 9999999999 }, signature: "0x12" }) };
        }
        if (url.includes("/ballot/submit-encrypted")) {
          return { ok: true, json: async () => ({ ballot_uuid: "uuid-1", ciphertext_hash: "0x" + "b".repeat(64), offchain_pointer: "local://uuid-1" }) };
        }
        return { ok: true, json: async () => ({ ok: true }) };
      })
    );

    render(
      <MemoryRouter>
        <ConfigProvider>
          <SessionProvider>
            <BallotCast />
          </SessionProvider>
        </ConfigProvider>
      </MemoryRouter>
    );

    await waitFor(() => expect(screen.getByText("General Election")).toBeTruthy());
    fireEvent.click(screen.getByText("Bob"));
    fireEvent.click(screen.getByRole("button", { name: "Encrypt (Paillier) & Cast Vote" }));
    fireEvent.click(screen.getByRole("button", { name: "Complete Face Step-Up" }));
    fireEvent.change(screen.getByLabelText(/Enter your 4-digit voting PIN/i), { target: { value: "4829" } });
    fireEvent.click(screen.getByRole("button", { name: "Encrypt & Submit" }));

    await waitFor(() => {
      expect(castVoteMock).toHaveBeenCalledTimes(1);
      expect(screen.getByText("Vote recorded on-chain")).toBeTruthy();
      expect(screen.getByText(/0xeeeeeeee/)).toBeTruthy();
      expect(screen.getByText(/0xdddddddd/)).toBeTruthy();
    });

    fireEvent.click(screen.getByRole("button", { name: "Verify on chain" }));
    await waitFor(() => {
      expect(screen.getByText(/Verified on-chain!/i)).toBeTruthy();
    });
  });
});
