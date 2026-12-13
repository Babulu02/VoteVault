import { afterEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import "../../i18n/config";
import LandingPage from "../LandingPage";
import ResultsPage from "../ResultsPage";
import * as web3Service from "../../services/web3";

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

describe("Phase 6 Public Dashboard & Results", () => {
  it("renders aggregate counts and 5-step How It Works on LandingPage", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue({
        ok: true,
        json: async () => ({
          open_elections_count: 2,
          registered_voters_count: 45,
          published_results_count: 3,
        }),
      })
    );

    render(
      <MemoryRouter>
        <LandingPage />
      </MemoryRouter>
    );

    await waitFor(() => {
      expect(screen.getByText("45")).toBeTruthy();
      expect(screen.getByText("2")).toBeTruthy();
      expect(screen.getByText("3")).toBeTruthy();
    });

    expect(screen.getByText("How It Works")).toBeTruthy();
    expect(screen.getByText("Face Check")).toBeTruthy();
    expect(screen.getByText("Verify Receipt")).toBeTruthy();
  });

  it("verifies published election results on-chain showing MATCH and MISMATCH", async () => {
    const hashA = "0x" + "a".repeat(64);
    const hashMismatch = "0x" + "f".repeat(64);

    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue({
        ok: true,
        json: async () => [
          {
            id: 1,
            onchain_id: 1,
            title: "Student Council 2026",
            state: "Tallied",
            winner_candidate_index: 0,
            winner_name: "Alice",
            is_majority: true,
            is_tie: false,
            tie_break_method: null,
            tie_break_reason: null,
            tally_hash: hashA,
            publish_tx_hash: "0x" + "b".repeat(64),
            published_at: new Date().toISOString(),
            end_time: null,
            positions: [
              {
                id: 1,
                onchain_position_id: 1,
                name: "President",
                candidates: ["Alice", "Bob"],
                tally_counts: [10, 4],
                tally_hash: hashA,
              },
            ],
          },
        ],
      })
    );

    const electionsMock = vi
      .fn()
      .mockResolvedValueOnce({
        tallyHash: hashA,
        winnerId: 0n,
        isTie: false,
        resultPublished: true,
      })
      .mockResolvedValueOnce({
        tallyHash: hashMismatch,
        winnerId: 0n,
        isTie: false,
        resultPublished: true,
      });

    vi.spyOn(web3Service, "getReadOnlyEVotingContract").mockReturnValue({
      elections: electionsMock,
    } as unknown as ReturnType<typeof web3Service.getReadOnlyEVotingContract>);

    render(
      <MemoryRouter>
        <ResultsPage contractAddress="0x5FbDB2315678afecb367f032d93F642f64180aa3" />
      </MemoryRouter>
    );

    await waitFor(() => {
      expect(screen.getByText("Student Council 2026")).toBeTruthy();
      expect(screen.getAllByText("Alice").length).toBeGreaterThanOrEqual(1);
      expect(screen.getByText("Majority (>50%)")).toBeTruthy();
    });

    fireEvent.click(screen.getByText("Verify on chain"));
    await waitFor(() => {
      expect(screen.getByText("MATCH")).toBeTruthy();
    });

    fireEvent.click(screen.getByText("Verify on chain"));
    await waitFor(() => {
      expect(screen.getByText("MISMATCH")).toBeTruthy();
    });
  });
});
