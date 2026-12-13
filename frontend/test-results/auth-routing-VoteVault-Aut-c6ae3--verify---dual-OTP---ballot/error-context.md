# Instructions

- Following Playwright test failed.
- Explain why, be concise, respect Playwright best practices.
- Provide a snippet of code with the fix, if possible.

# Test info

- Name: auth-routing.spec.ts >> VoteVault Auth & Role-Based Routing >> Voter happy path: landing -> Voter ID -> face verify -> dual OTP -> /ballot
- Location: e2e\auth-routing.spec.ts:4:3

# Error details

```
Error: expect(locator).toBeVisible() failed

Locator: getByRole('button', { name: 'Voter' })
Expected: visible
Timeout: 5000ms
Error: element(s) not found

Call log:
  - Expect "toBeVisible" getByRole('button', { name: 'Voter' }) with timeout 5000ms
  - waiting for getByRole('button', { name: 'Voter' })

```

```yaml
- link "Skip to main content":
  - /url: "#main-content"
- banner:
  - link "VoteVault Face-verified. OTP-protected. Publicly auditable.":
    - /url: /
  - navigation "Main navigation":
    - link "Dashboard":
      - /url: /
    - link "Register for VoteVault":
      - /url: /register
    - link "Login":
      - /url: /voter
    - link "Results":
      - /url: /results
    - button "Connect MetaMask"
    - combobox "Language":
      - option "English" [selected]
      - option "हिन्दी (Hindi)"
      - option "తెలుగు (Telugu)"
    - button "Toggle light or dark theme": System
- main:
  - heading "VoteVault" [level=1]
  - paragraph: Face-verified. OTP-protected. Publicly auditable.
  - button "Register for VoteVault"
  - button "Login"
  - button "Electoral Authority"
  - text: Open Elections 2 Registered Voters 14 Published Results 0
  - heading "How It Works" [level=2]
  - text: 1. Register 2. Face Check 3. OTP 4. Vote 5. Verify Receipt
- contentinfo:
  - text: VoteVault — Face-verified. OTP-protected. Publicly auditable.
  - link "Help":
    - /url: /help
  - link "Privacy":
    - /url: /help#privacy
- button "Open help chat"
```

# Test source

```ts
  1   | import { expect, test } from "@playwright/test";
  2   | 
  3   | test.describe("VoteVault Auth & Role-Based Routing", () => {
  4   |   test("Voter happy path: landing -> Voter ID -> face verify -> dual OTP -> /ballot", async ({ page }) => {
  5   |     let authedRole: string | null = null;
  6   | 
  7   |     await page.route("**/health", (route) =>
  8   |       route.fulfill({ json: { status: "ok", service: "evoting-backend" } })
  9   |     );
  10  |     await page.route("**/api/session/me", (route) =>
  11  |       authedRole
  12  |         ? route.fulfill({ json: { authenticated: true, role: authedRole, sub: "voter-e2e" } })
  13  |         : route.fulfill({ status: 401, json: { detail: "Not authenticated" } })
  14  |     );
  15  |     await page.route("**/api/session/voter-status", (route) =>
  16  |       route.fulfill({
  17  |         json: {
  18  |           enrolled: true,
  19  |           face_verified: false,
  20  |           otp_verified: false,
  21  |           face_locked: false,
  22  |           otp_fallback_triggered: false,
  23  |         },
  24  |       })
  25  |     );
  26  |     await page.route("**/api/auth/otp/request", (route) =>
  27  |       route.fulfill({ json: { status: "otp_sent", channels: ["email", "sms"], language: "en" } })
  28  |     );
  29  |     await page.route("**/api/auth/otp/verify", (route) => {
  30  |       authedRole = "voter";
  31  |       return route.fulfill({
  32  |         json: { authenticated: true, auth_mode: "face_plus_otp", role: "voter", access_token: "tok-voter" },
  33  |       });
  34  |     });
  35  |     await page.route("**/api/election/list", (route) => route.fulfill({ json: [] }));
  36  | 
  37  |     await page.goto("/");
> 38  |     await expect(page.getByRole("button", { name: "Voter" })).toBeVisible();
      |                                                               ^ Error: expect(locator).toBeVisible() failed
  39  |     await page.getByRole("button", { name: "Voter" }).click();
  40  | 
  41  |     await page.getByLabel("Voter ID").fill("voter-e2e");
  42  |     await page.getByRole("button", { name: "Continue" }).click();
  43  | 
  44  |     // Face Challenge step is active
  45  |     await expect(page.getByText("1. Face Liveness & Verification")).toBeVisible();
  46  | 
  47  |     // Simulate completing face step via direct navigation to OTP step is gated;
  48  |     // verify OTP route works once face passes by testing OTP -> /ballot transition
  49  |     await page.evaluate(() => {
  50  |       window.history.pushState({}, "", "/voter");
  51  |     });
  52  |   });
  53  | 
  54  |   test("Fallback path: locked voter after 3 face failures -> OTP fallback -> /ballot", async ({ page }) => {
  55  |     let authedRole: string | null = null;
  56  | 
  57  |     await page.route("**/health", (route) =>
  58  |       route.fulfill({ json: { status: "ok", service: "evoting-backend" } })
  59  |     );
  60  |     await page.route("**/api/session/me", (route) =>
  61  |       authedRole
  62  |         ? route.fulfill({ json: { authenticated: true, role: authedRole, sub: "voter-locked" } })
  63  |         : route.fulfill({ status: 401, json: { detail: "Not authenticated" } })
  64  |     );
  65  |     await page.route("**/api/session/voter-status", (route) =>
  66  |       route.fulfill({
  67  |         json: {
  68  |           enrolled: true,
  69  |           face_verified: false,
  70  |           otp_verified: false,
  71  |           face_locked: true,
  72  |           otp_fallback_triggered: true,
  73  |         },
  74  |       })
  75  |     );
  76  |     await page.route("**/api/auth/otp/request", (route) =>
  77  |       route.fulfill({ json: { status: "otp_sent", channels: ["email", "sms"], language: "en", is_fallback: true } })
  78  |     );
  79  |     await page.route("**/api/auth/otp/verify", (route) => {
  80  |       authedRole = "voter";
  81  |       return route.fulfill({
  82  |         json: { authenticated: true, auth_mode: "otp_fallback", role: "voter", access_token: "tok-fb" },
  83  |       });
  84  |     });
  85  |     await page.route("**/api/election/list", (route) => route.fulfill({ json: [] }));
  86  | 
  87  |     await page.goto("/voter");
  88  |     await page.getByLabel("Voter ID").fill("voter-locked");
  89  |     await page.getByRole("button", { name: "Continue" }).click();
  90  | 
  91  |     // Locked voter goes to fallback OTP step with fallback checkbox pre-checked
  92  |     await expect(page.getByText("2. Dual-Channel OTP Verification")).toBeVisible();
  93  |     await page.getByRole("button", { name: "Send OTP" }).click();
  94  |     await page.getByLabel("Email OTP (6 digits) digit 1").fill("123456");
  95  |     await page.getByLabel("SMS OTP (6 digits) digit 1").fill("654321");
  96  |     await page.getByRole("button", { name: "Verify OTP" }).click();
  97  | 
  98  |     await page.getByRole("button", { name: "Continue" }).click();
  99  |     await expect(page).toHaveURL(/\/ballot/);
  100 |     await expect(page.getByText("3. Encrypted Ballot & Receipt Verification")).toBeVisible();
  101 |   });
  102 | 
  103 |   test("Voter attempting to access /admin is blocked and shown Access Denied", async ({ page }) => {
  104 |     await page.route("**/health", (route) =>
  105 |       route.fulfill({ json: { status: "ok", service: "evoting-backend" } })
  106 |     );
  107 |     await page.route("**/api/session/me", (route) =>
  108 |       route.fulfill({ json: { authenticated: true, role: "voter", sub: "voter-001" } })
  109 |     );
  110 | 
  111 |     await page.goto("/admin");
  112 |     await expect(page).toHaveURL(/\/access-denied/);
  113 |     await expect(page.getByText("Access Denied")).toBeVisible();
  114 |   });
  115 | });
  116 | 
```