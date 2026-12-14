import { expect, test } from "@playwright/test";

test.describe("Voter Login (Voter ID + OTP) & Step-Up Vote (Face + PIN + Fallback)", () => {
  test("voter login via Voter ID + OTP and step-up vote with mocked camera & MetaMask", async ({ page }) => {
    let authed = false;

    await page.addInitScript(() => {
      // Mock camera MediaStream + canvas video dimensions
      const createFakeStream = () => {
        const c = document.createElement("canvas");
        c.width = 640;
        c.height = 480;
        const ctx = c.getContext("2d");
        if (ctx) {
          ctx.fillStyle = "#888";
          ctx.fillRect(0, 0, 640, 480);
        }
        return typeof c.captureStream === "function" ? c.captureStream(5) : new MediaStream();
      };
      Object.defineProperty(navigator, "mediaDevices", {
        value: { getUserMedia: async () => createFakeStream() },
        configurable: true,
      });
      HTMLVideoElement.prototype.play = async function () {};
      Object.defineProperty(HTMLVideoElement.prototype, "videoWidth", { get: () => 640 });
      Object.defineProperty(HTMLVideoElement.prototype, "videoHeight", { get: () => 480 });

      // Mock MetaMask
      (window as unknown as { ethereum?: unknown }).ethereum = {
        request: async ({ method }: { method: string }) => {
          if (method === "eth_accounts" || method === "eth_requestAccounts") {
            return ["0x70997970C51812dc3A010C7d01b50e0d17dc79C8"];
          }
          if (method === "eth_chainId") return "0x7a69";
          return null;
        },
      };
    });

    await page.route("**/health", (route) => route.fulfill({ json: { status: "ok", service: "evoting-backend" } }));
    await page.route("**/api/config", (route) =>
      route.fulfill({
        json: {
          contractAddress: "0x5FbDB2315678afecb367f032d93F642f64180aa3",
          chainId: 31337,
          networkName: "Hardhat Local",
          rpcUrl: "http://127.0.0.1:8545",
          abiVersion: "2.0.0",
          devMode: false,
          voteSubmission: "relayer",
          pinEnabled: true,
        },
      })
    );
    await page.route("**/api/session/me", (route) =>
      authed
        ? route.fulfill({ json: { authenticated: true, role: "voter", sub: "ABC123", full_name: "Test Voter" } })
        : route.fulfill({ status: 401, json: { detail: "Not authenticated" } })
    );
    await page.route("**/api/auth/login/otp-request", (route) =>
      route.fulfill({
        json: {
          status: "ok",
          message: "If this Voter ID is registered, a verification code has been sent to the registered contact.",
          masked_contact: "t****r@example.com",
        },
      })
    );
    await page.route("**/api/auth/login/otp-verify", (route) => {
      authed = true;
      return route.fulfill({
        json: { authenticated: true, role: "voter", sub: "ABC123", full_name: "Test Voter", access_token: "tok-v1" },
      });
    });
    await page.route("**/api/election/list", (route) =>
      route.fulfill({
        json: [
          {
            id: 1,
            onchain_id: 1,
            title: "Mock Election",
            state: "Open",
            end_time: new Date(Date.now() + 300_000).toISOString(),
            positions: [{ id: 1, onchain_position_id: 1, name: "President", candidates: ["Alice", "Bob"] }],
          },
        ],
      })
    );
    await page.route("**/api/election/my-voted", (route) => route.fulfill({ json: { voted_positions: {} } }));
    await page.route("**/api/election/public-key", (route) => route.fulfill({ json: { n: "3233", g: "3234" } }));
    await page.route("**/api/face/challenge", (route) =>
      route.fulfill({ json: { nonce: "n-1", poses: ["center", "left", "right"] } })
    );
    await page.route("**/api/face/pose-preview", async (route) => {
      const body = JSON.parse(route.request().postData() || "{}");
      return route.fulfill({
        json: {
          face_count: 1,
          yaw_deg: 0,
          pitch_deg: 0,
          roll_deg: 0,
          detected_pose: body.target_pose || "center",
          quality_ok: true,
          position_ok: true,
          position_hint: "Hold steady",
          oval_width_ratio: 0.45,
          width: 640,
          height: 480,
        },
      });
    });
    await page.route("**/api/face/verify", (route) =>
      route.fulfill({ json: { verified: true, face_token: "face-stepup-tok", expires_in_seconds: 120, similarities: {} } })
    );
    await page.route("**/vote/authorize", (route) =>
      route.fulfill({
        json: {
          contractAddress: "0x5FbDB2315678afecb367f032d93F642f64180aa3",
          chainId: 31337,
          voucher: { nonce: "0x" + "1".repeat(64) },
          signature: "0x" + "2".repeat(130),
        },
      })
    );
    await page.route("**/api/election/ballot/submit-encrypted", (route) =>
      route.fulfill({ json: { ballot_uuid: "b-1", ciphertext_hash: "0x" + "a".repeat(64) } })
    );
    await page.route("**/api/election/ballot/relay", (route) =>
      route.fulfill({ json: { tx_hash: "0x" + "d".repeat(64), receipt_code: "0x" + "e".repeat(64) } })
    );

    // 1. Login with Voter ID + OTP (no camera, no enroll)
    await page.goto("/login");
    await expect(page.locator("video")).toHaveCount(0);
    await page.getByPlaceholder("e.g. ABC123").fill("ABC123");
    await page.getByRole("button", { name: /Send OTP/i }).click();
    await expect(page.getByText(/t\*\*\*\*r@example\.com/).first()).toBeVisible();

    const otpInputs = page.locator("input[inputmode='numeric']");
    for (let i = 0; i < 6; i++) {
      await otpInputs.nth(i).fill(String(i + 1));
    }
    await page.getByRole("button", { name: /Verify OTP/i }).click();
    await page.waitForURL("**/ballot");

    // 2. Select candidate -> Confirm -> Face check -> PIN -> Receipt
    await page.getByText("Alice", { exact: true }).click();
    await page.getByRole("button", { name: /Encrypt \(Paillier\) & Cast Vote/i }).click();
    await page.getByRole("button", { name: /Verify with Random Challenge/i }).click();

    await expect(page.getByLabel(/Enter your 4-digit voting PIN/i)).toBeVisible({ timeout: 25000 });
    await page.getByLabel(/Enter your 4-digit voting PIN/i).fill("4829");
    await page.getByRole("button", { name: "Encrypt & Submit" }).click();
    await expect(page.getByText(/0xdddd/)).toBeVisible({ timeout: 10000 });
  });

  test("vote fallback path after 3 failed face attempts", async ({ page }) => {
    await page.addInitScript(() => {
      const createFakeStream = () => {
        const c = document.createElement("canvas");
        c.width = 640;
        c.height = 480;
        const ctx = c.getContext("2d");
        if (ctx) {
          ctx.fillStyle = "#888";
          ctx.fillRect(0, 0, 640, 480);
        }
        return typeof c.captureStream === "function" ? c.captureStream(5) : new MediaStream();
      };
      Object.defineProperty(navigator, "mediaDevices", {
        value: { getUserMedia: async () => createFakeStream() },
        configurable: true,
      });
      HTMLVideoElement.prototype.play = async function () {};
      Object.defineProperty(HTMLVideoElement.prototype, "videoWidth", { get: () => 640 });
      Object.defineProperty(HTMLVideoElement.prototype, "videoHeight", { get: () => 480 });
    });

    await page.route("**/health", (route) => route.fulfill({ json: { status: "ok", service: "evoting-backend" } }));
    await page.route("**/api/config", (route) =>
      route.fulfill({
        json: {
          contractAddress: "0x5FbDB2315678afecb367f032d93F642f64180aa3",
          chainId: 31337,
          networkName: "Hardhat Local",
          rpcUrl: "http://127.0.0.1:8545",
          abiVersion: "2.0.0",
          devMode: false,
          voteSubmission: "relayer",
          pinEnabled: true,
        },
      })
    );
    await page.route("**/api/session/me", (route) =>
      route.fulfill({ json: { authenticated: true, role: "voter", sub: "ABC123", full_name: "Test Voter" } })
    );
    await page.route("**/api/election/list", (route) =>
      route.fulfill({
        json: [
          {
            id: 1,
            onchain_id: 1,
            title: "Mock Election",
            state: "Open",
            end_time: new Date(Date.now() + 300_000).toISOString(),
            positions: [{ id: 1, onchain_position_id: 1, name: "President", candidates: ["Alice", "Bob"] }],
          },
        ],
      })
    );
    await page.route("**/api/election/my-voted", (route) => route.fulfill({ json: { voted_positions: {} } }));
    await page.route("**/api/face/challenge", (route) =>
      route.fulfill({ json: { nonce: "n-fail", poses: ["center", "left", "right"] } })
    );
    await page.route("**/api/face/pose-preview", async (route) => {
      const body = JSON.parse(route.request().postData() || "{}");
      return route.fulfill({
        json: {
          face_count: 1,
          yaw_deg: 0,
          pitch_deg: 0,
          roll_deg: 0,
          detected_pose: body.target_pose || "center",
          quality_ok: true,
          position_ok: true,
          position_hint: "Hold steady",
          oval_width_ratio: 0.45,
          width: 640,
          height: 480,
        },
      });
    });
    await page.route("**/api/face/verify", (route) =>
      route.fulfill({ json: { verified: false, reason: "Mismatch", failed_attempts: 3, fallback_required: true } })
    );
    await page.route("**/api/auth/vote-fallback/request", (route) =>
      route.fulfill({ json: { status: "otp_sent", channels: ["email", "sms"] } })
    );
    await page.route("**/api/auth/vote-fallback/verify", (route) =>
      route.fulfill({ json: { verified: true, face_token: "fb-tok", expires_in_seconds: 120, mode: "fallback" } })
    );

    await page.goto("/ballot");
    await page.getByText("Alice", { exact: true }).click();
    await page.getByRole("button", { name: /Encrypt \(Paillier\) & Cast Vote/i }).click();
    await page.getByRole("button", { name: /Verify with Random Challenge/i }).click();

    await expect(page.getByRole("button", { name: /Use OTP fallback/i })).toBeVisible({ timeout: 25000 });
    await page.getByRole("button", { name: /Use OTP fallback/i }).click();
    await page.getByRole("button", { name: /Send Dual-Channel OTP/i }).click();

    const otpInputs = page.locator("input[inputmode='numeric']");
    for (let i = 0; i < 12; i++) {
      await otpInputs.nth(i).fill(String((i % 6) + 1));
    }
    await page.getByRole("button", { name: /Verify Fallback OTP/i }).click();
    await expect(page.getByLabel(/Enter your 4-digit voting PIN/i)).toBeVisible();
  });
});
