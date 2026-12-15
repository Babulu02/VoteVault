import { afterEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import "../../i18n/config";
import { SessionProvider } from "../../context/SessionContext";
import AdminDashboard from "../AdminDashboard";
import ApproverPage from "../../pages/ApproverPage";

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

describe("Phase 5 AdminDashboard & ApproverPage", () => {
  it("validates timer > 0, renders tie-break form, verifies audit integrity, and shows only Voter ID + Name in Registered Voters", async () => {
    const fetchMock = vi.fn().mockImplementation(async (url: string, init?: RequestInit) => {
      if (url.includes("/api/session/me")) {
        return { ok: true, json: async () => ({ authenticated: true, role: "admin", sub: "admin1" }) };
      }
      if (url.includes("/api/election/admin/overview")) {
        return {
          ok: true,
          json: async () => ({
            registered_voters_count: 2,
            votes_cast_count: 2,
            voters: [],
            audit_logs: [
              {
                id: 1,
                voter_id: "admin1",
                action: "ELECTION_CREATED",
                result: "SUCCESS",
                reason: "Campus",
                timestamp: new Date().toISOString(),
              },
            ],
          }),
        };
      }
      if (url.includes("/api/election/list")) {
        return {
          ok: true,
          json: async () => [
            {
              id: 7,
              onchain_id: 1,
              title: "Tie Election",
              state: "TIE",
              is_tie: true,
              votes_cast: 2,
              positions: [{ id: 1, name: "President", candidates: ["Alice", "Bob"] }],
            },
          ],
        };
      }
      if (url.includes("/api/election/7/tie-break")) {
        expect(init?.method).toBe("POST");
        return { ok: true, json: async () => ({ state: "Tallied", winner_name: "Bob" }) };
      }
      if (url.includes("/api/election/admin/voters")) {
        return {
          ok: true,
          json: async () => ({
            total: 1,
            voters: [{ voter_id: "ABC123", full_name: "Asha Rao" }],
          }),
        };
      }
      if (url.includes("/api/audit/verify")) {
        return {
          ok: true,
          json: async () => ({ valid: true, checked_rows: 5, broken_row_id: null }),
        };
      }
      return { ok: true, json: async () => ({}) };
    });

    vi.stubGlobal("fetch", fetchMock);

    render(
      <MemoryRouter initialEntries={["/admin?section=dashboard"]}>
        <SessionProvider>
          <AdminDashboard contractAddress="" />
        </SessionProvider>
      </MemoryRouter>
    );

    await waitFor(() => {
      expect(screen.getByText("Tie Election")).toBeTruthy();
    });

    // Timer validation: fill title/position/candidates with 0 duration
    fireEvent.change(screen.getByPlaceholderText("e.g. Student Council Election"), { target: { value: "New Poll" } });
    fireEvent.change(screen.getByPlaceholderText("e.g. President"), { target: { value: "Chair" } });
    fireEvent.change(screen.getByPlaceholderText("e.g. Alice, Bob, Carol"), { target: { value: "X, Y" } });
    fireEvent.change(screen.getByLabelText("Minutes"), { target: { value: "0" } });
    fireEvent.click(screen.getByText("Create & Open Election"));

    await waitFor(() => {
      expect(screen.getByText("Election duration must be greater than 0 seconds.")).toBeTruthy();
    });

    // Tie-break form
    fireEvent.click(screen.getByText("Record Tie-Break Decision"));
    fireEvent.change(screen.getByPlaceholderText("Document observer/rule details"), {
      target: { value: "Coin toss observed" },
    });
    fireEvent.click(screen.getByText("Save Tie-Break"));

    await waitFor(() => {
      expect(screen.getByText(/Tie-break recorded\. Winner: Bob/)).toBeTruthy();
    });
    cleanup();

    // Registered Voters section via ?section=voters
    render(
      <MemoryRouter initialEntries={["/admin?section=voters"]}>
        <SessionProvider>
          <AdminDashboard contractAddress="" />
        </SessionProvider>
      </MemoryRouter>
    );
    await waitFor(() => {
      expect(screen.getByText("ABC123")).toBeTruthy();
      expect(screen.getByText("Asha Rao")).toBeTruthy();
    });
    cleanup();

    // Audit Logs section via ?section=audit + Verify Log Integrity
    render(
      <MemoryRouter initialEntries={["/admin?section=audit"]}>
        <SessionProvider>
          <AdminDashboard contractAddress="" />
        </SessionProvider>
      </MemoryRouter>
    );
    await waitFor(() => {
      expect(screen.getByText("Verify Log Integrity")).toBeTruthy();
    });
    fireEvent.click(screen.getByText("Verify Log Integrity"));
    await waitFor(() => {
      expect(screen.getByText("Audit chain verified: 5 rows intact.")).toBeTruthy();
    });
  });

  it("renders pending admins in ApproverPage and enforces rejection reason", async () => {
    const fetchMock = vi.fn().mockImplementation(async (url: string, init?: RequestInit) => {
      if (url.includes("/api/session/me")) {
        return { ok: true, json: async () => ({ authenticated: true, role: "approver", sub: "approver1" }) };
      }
      if (url.includes("/api/approver/pending-admins")) {
        return {
          ok: true,
          json: async () => [
            {
              id: 11,
              username: "ea_user",
              full_name: "Electoral Officer",
              email: "ea@example.com",
              aadhaar_last4: "9012",
              status: "PENDING_APPROVAL",
              created_at: new Date().toISOString(),
            },
          ],
        };
      }
      if (url.includes("/api/approver/admins/11/reject")) {
        expect(init?.method).toBe("POST");
        return { ok: true, json: async () => ({ status: "REJECTED" }) };
      }
      return { ok: true, json: async () => ({}) };
    });

    vi.stubGlobal("fetch", fetchMock);

    render(
      <MemoryRouter>
        <SessionProvider>
          <ApproverPage />
        </SessionProvider>
      </MemoryRouter>
    );

    await waitFor(() => {
      expect(screen.getByText("ea_user")).toBeTruthy();
      expect(screen.getByText("XXXX XXXX 9012")).toBeTruthy();
    });

    fireEvent.click(screen.getByText("Reject"));
    fireEvent.click(screen.getByText("Confirm Reject"));
    await waitFor(() => {
      expect(screen.getByText("Please provide a reason for rejection (at least 3 characters).")).toBeTruthy();
    });

    fireEvent.change(screen.getByPlaceholderText("Enter reason for rejection"), {
      target: { value: "Incomplete verification" },
    });
    fireEvent.click(screen.getByText("Confirm Reject"));
    await waitFor(() => {
      expect(screen.getByText("Admin account rejected and notified by email.")).toBeTruthy();
    });
  });
});
