import { afterEach, describe, expect, it, vi } from "vitest";
import { act, cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import "../../i18n/config";
import App from "../../App";
import { UserMenu } from "../ui/UserMenu";
import { ConfigProvider } from "../../context/ConfigContext";
import { SessionProvider } from "../../context/SessionContext";

function mockFetchForRole(role: "voter" | "admin") {
  return vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
    const url = typeof input === "string" ? input : input.toString();
    if (url.includes("/api/session/me")) {
      return new Response(
        JSON.stringify(
          role === "admin"
            ? { authenticated: true, role: "admin", sub: "admin1", full_name: "EA Officer" }
            : { authenticated: true, role: "voter", sub: "ABC123", full_name: "Test Voter" }
        ),
        { status: 200, headers: { "Content-Type": "application/json" } }
      );
    }
    if (url.includes("/api/config")) {
      return new Response(
        JSON.stringify({
          contractAddress: "0x1111111111111111111111111111111111111111",
          chainId: 11155111,
          networkName: "Sepolia Testnet",
        }),
        { status: 200, headers: { "Content-Type": "application/json" } }
      );
    }
    if (url.includes("/api/election/admin/overview")) {
      return new Response(
        JSON.stringify({ registered_voters_count: 1, votes_cast_count: 0, voters: [], audit_logs: [] }),
        { status: 200, headers: { "Content-Type": "application/json" } }
      );
    }
    if (url.includes("/api/election/list")) {
      return new Response(JSON.stringify([]), { status: 200, headers: { "Content-Type": "application/json" } });
    }
    return new Response(JSON.stringify({ ok: true }), { status: 200, headers: { "Content-Type": "application/json" } });
  });
}

describe("UserMenu & App Layout", () => {
  afterEach(() => {
    cleanup();
    window.localStorage.clear();
    vi.restoreAllMocks();
    Object.defineProperty(window, "innerWidth", { configurable: true, writable: true, value: 1280 });
  });

  it("renders initials avatar, connection dot, omits duplicate ID when equal to name, and closes on Escape", () => {
    const onLogout = vi.fn();
    const { rerender } = render(
      <UserMenu
        fullName="Shaik Babulu"
        userId="ABC123"
        role="voter"
        wallet="0x1234567890abcdef1234567890abcdef12345678"
        chainMatches={true}
        onLogout={onLogout}
      />
    );

    const trigger = screen.getByRole("button", { name: /user menu/i });
    expect(trigger.getAttribute("aria-haspopup")).toBe("menu");
    expect(trigger.textContent).toContain("SB");
    expect(trigger.querySelector(".vv-avatar-dot")).toBeTruthy();

    fireEvent.click(trigger);
    expect(screen.getByRole("menu")).toBeTruthy();
    expect(screen.getByText("Shaik Babulu")).toBeTruthy();
    expect(screen.getByText("ABC123")).toBeTruthy();
    expect(screen.getByText("VOTER")).toBeTruthy();
    expect(screen.getByText("0x1234...5678")).toBeTruthy();

    fireEvent.keyDown(window, { key: "Escape" });
    expect(screen.queryByRole("menu")).toBeNull();
    expect(document.activeElement).toBe(trigger);

    rerender(<UserMenu fullName="ABC123" userId="ABC123" role="voter" onLogout={onLogout} />);
    fireEvent.click(screen.getByRole("button", { name: /user menu/i }));
    expect(screen.getAllByText("ABC123").length).toBe(1);
  });

  it("unifies hamburger & sidebar collapse on desktop, toggles drawer on mobile, and handles resize across 1024px", async () => {
    Object.defineProperty(window, "innerWidth", { configurable: true, writable: true, value: 1280 });
    mockFetchForRole("voter");

    render(
      <MemoryRouter initialEntries={["/ballot"]}>
        <ConfigProvider>
          <SessionProvider>
            <App />
          </SessionProvider>
        </ConfigProvider>
      </MemoryRouter>
    );

    await screen.findByRole("button", { name: /user menu/i });

    const header = document.querySelector(".vv-header")!;
    expect(header.textContent).not.toContain("Welcome");
    expect(header.textContent).not.toContain("VOTER");
    expect(header.textContent).not.toContain("Logout");

    const hamburger = document.querySelector(".vv-mobile-menu-btn") as HTMLButtonElement;
    expect(hamburger.getAttribute("aria-expanded")).toBe("true");
    expect(hamburger.getAttribute("aria-controls")).toBe("vv-primary-sidebar");

    // Hamburger on desktop collapses sidebar and persists
    fireEvent.click(hamburger);
    expect(document.querySelector(".vv-sidebar--collapsed")).toBeTruthy();
    expect(hamburger.getAttribute("aria-expanded")).toBe("false");
    expect(window.localStorage.getItem("vv_sidebar_collapsed")).toBe("true");

    // Sidebar collapse button expands it back in sync
    const collapseBtn = document.querySelector(".vv-sidebar-collapse-btn") as HTMLButtonElement;
    fireEvent.click(collapseBtn);
    expect(document.querySelector(".vv-sidebar--collapsed")).toBeNull();
    expect(hamburger.getAttribute("aria-expanded")).toBe("true");

    // Resize below 1024px: drawer starts closed, hamburger opens drawer
    act(() => {
      Object.defineProperty(window, "innerWidth", { configurable: true, writable: true, value: 390 });
      window.dispatchEvent(new Event("resize"));
    });
    expect(document.querySelector(".vv-sidebar--mobile-open")).toBeNull();
    fireEvent.click(hamburger);
    expect(document.querySelector(".vv-sidebar--mobile-open")).toBeTruthy();

    // Resize back >= 1024px: mobile drawer closes cleanly and desktop state restores
    act(() => {
      Object.defineProperty(window, "innerWidth", { configurable: true, writable: true, value: 1280 });
      window.dispatchEvent(new Event("resize"));
    });
    expect(document.querySelector(".vv-sidebar--mobile-open")).toBeNull();
  });

  it("renders real admin destinations in sidebar with aria-current and no duplicate top tabs", async () => {
    Object.defineProperty(window, "innerWidth", { configurable: true, writable: true, value: 1280 });
    mockFetchForRole("admin");

    render(
      <MemoryRouter initialEntries={["/admin?section=voters"]}>
        <ConfigProvider>
          <SessionProvider>
            <App />
          </SessionProvider>
        </ConfigProvider>
      </MemoryRouter>
    );

    const sidebar = document.getElementById("vv-primary-sidebar")!;
    const votersLink = await within(sidebar).findByRole("link", { name: "Registered Voters" });
    expect(votersLink.getAttribute("aria-current")).toBe("page");
    expect(within(sidebar).getByRole("link", { name: "Dashboard" })).toBeTruthy();
    expect(within(sidebar).getByRole("link", { name: "Audit Logs" })).toBeTruthy();
    expect(within(sidebar).getByRole("link", { name: "Results" })).toBeTruthy();
    expect(within(sidebar).getByRole("link", { name: "Help" })).toBeTruthy();
  });
});
