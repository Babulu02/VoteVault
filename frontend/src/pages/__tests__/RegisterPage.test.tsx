import { afterEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import "../../i18n/config";
import RegisterPage from "../RegisterPage";
import ForgotVoterId from "../../components/ForgotVoterId";
import { isValidAadhaar } from "../../utils/aadhaar";

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

describe("RegisterPage & Aadhaar Verhoeff & Consent Gate", () => {
  it("uses placeholders with no prefilled values and validates Verhoeff + consent gate", async () => {
    const fetchMock = vi.fn().mockImplementation(async (url: string) => {
      if (url.includes("/api/voter/register/verify-otp")) {
        return { ok: true, json: async () => ({ verified: true, verification_token: "tok" }) };
      }
      return { ok: true, json: async () => ({ status: "otp_sent" }) };
    });
    vi.stubGlobal("fetch", fetchMock);

    render(
      <MemoryRouter>
        <RegisterPage />
      </MemoryRouter>
    );

    const nameInput = screen.getByLabelText("Full Name") as HTMLInputElement;
    const aadhaarInput = screen.getByLabelText("Aadhaar Number") as HTMLInputElement;
    expect(nameInput.value).toBe("");
    expect(nameInput.placeholder).toBe("e.g. Your Name");
    expect(aadhaarInput.value).toBe("");
    expect(aadhaarInput.placeholder).toBe("1234 5678 9012");

    // Valid & invalid Verhoeff check
    expect(isValidAadhaar("234567890124")).toBe(true);
    expect(isValidAadhaar("234567890127")).toBe(false);

    // Fill adult details + OTP
    fireEvent.change(nameInput, { target: { value: "Test Voter" } });
    fireEvent.change(screen.getByLabelText("Date of Birth"), { target: { value: "2000-01-15" } });
    fireEvent.change(aadhaarInput, { target: { value: "234567890124" } });
    fireEvent.change(screen.getByLabelText("Email"), { target: { value: "test@example.com" } });
    fireEvent.click(screen.getByRole("button", { name: "Send OTP" }));

    await waitFor(() => {
      expect(screen.getByLabelText(/digit 1/i)).toBeTruthy();
    });
    for (let i = 1; i <= 6; i++) {
      fireEvent.change(screen.getByLabelText(new RegExp(`digit ${i}$`, "i")), { target: { value: String(i) } });
    }
    fireEvent.click(screen.getByRole("button", { name: "Next" }));

    // Step 2: Consent gate — Next must be disabled until checkbox is ticked
    await waitFor(() => {
      expect(screen.getByRole("checkbox")).toBeTruthy();
    });
    const nextBtn = screen.getByRole("button", { name: "Next" }) as HTMLButtonElement;
    expect(nextBtn.disabled).toBe(true);

    const checkbox = screen.getByRole("checkbox") as HTMLInputElement;
    expect(checkbox.checked).toBe(false);
    fireEvent.click(checkbox);
    expect(nextBtn.disabled).toBe(false);
  });

  it("ForgotVoterId uses placeholders and displays generic server response", async () => {
    const fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      json: async () => ({ status: "ok", message: "If an account matches, a verification code has been sent." }),
    });
    vi.stubGlobal("fetch", fetchMock);

    render(<ForgotVoterId />);
    const emailInput = screen.getByLabelText("Email") as HTMLInputElement;
    expect(emailInput.value).toBe("");
    expect(emailInput.placeholder).toBe("name@example.com");

    fireEvent.change(emailInput, { target: { value: "missing@example.com" } });
    fireEvent.click(screen.getByRole("button", { name: "Send OTP" }));

    await waitFor(() => {
      expect(screen.getByText("If an account matches, a verification code has been sent.")).toBeTruthy();
    });
  });
});
