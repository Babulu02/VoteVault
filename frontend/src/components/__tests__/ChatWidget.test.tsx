import { afterEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import i18n from "../../i18n/config";
import ChatWidget from "../ChatWidget";

afterEach(async () => {
  cleanup();
  vi.restoreAllMocks();
  await i18n.changeLanguage("en");
});

describe("ChatWidget icon-only launcher", () => {
  it("renders no visible text, has accessible name, toggles aria-expanded, and closes on Esc", () => {
    render(
      <MemoryRouter>
        <ChatWidget />
      </MemoryRouter>
    );

    const launcher = screen.getByRole("button", { name: "Open help chat" });
    expect(launcher.textContent?.trim()).toBe("");
    expect(launcher.getAttribute("aria-expanded")).toBe("false");
    expect(launcher.getAttribute("aria-controls")).toBe("vv-help-chat-panel");
    expect(launcher.getAttribute("title")).toBe("Open help chat");

    fireEvent.click(launcher);
    expect(launcher.getAttribute("aria-expanded")).toBe("true");
    expect(launcher.getAttribute("aria-label")).toBe("Close help chat");
    expect(screen.getByText("Answers come from official help pages only.")).toBeTruthy();

    fireEvent.keyDown(document, { key: "Escape" });
    expect(launcher.getAttribute("aria-expanded")).toBe("false");
    expect(launcher.getAttribute("aria-label")).toBe("Open help chat");
    expect(document.activeElement).toBe(launcher);
  });

  it("sends active i18n language (te/hi) to POST /chat and renders localized response", async () => {
    await i18n.changeLanguage("te");
    const fetchSpy = vi.spyOn(globalThis, "fetch").mockResolvedValue({
      ok: true,
      json: async () => ({
        answer: "తెలుగు సమాధానం",
        citations: ["registration.md#q1"],
        refused: false,
      }),
    } as Response);

    render(
      <MemoryRouter>
        <ChatWidget embedded />
      </MemoryRouter>
    );

    const input = screen.getByRole("textbox");
    fireEvent.change(input, { target: { value: "నమోదు ఎలా?" } });
    fireEvent.keyDown(input, { key: "Enter" });

    await waitFor(() => {
      expect(screen.getByText("తెలుగు సమాధానం")).toBeTruthy();
    });
    expect(fetchSpy).toHaveBeenCalledWith(
      expect.stringMatching(/\/chat$/),
      expect.objectContaining({
        method: "POST",
        body: JSON.stringify({ message: "నమోదు ఎలా?", language: "te" }),
      })
    );
  });
});
