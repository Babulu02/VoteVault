import { afterEach, describe, expect, it } from "vitest";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import "../../i18n/config";
import ChatWidget from "../ChatWidget";

afterEach(() => {
  cleanup();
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
});
