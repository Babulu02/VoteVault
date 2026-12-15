import { test, expect } from "@playwright/test";
import AxeBuilder from "@axe-core/playwright";
import fs from "node:fs";
import path from "node:path";

const SCREENSHOT_DIR = path.resolve(process.cwd(), "..", "evaluation", "results", "screenshots");
fs.mkdirSync(SCREENSHOT_DIR, { recursive: true });

const BREAKPOINTS = [360, 390, 768, 1024, 1440];
const NARROW_WIDTHS = [320, 360, 390, 430];
const THEMES = ["light", "dark"] as const;

async function mockCommonApis(page: import("@playwright/test").Page, role: "guest" | "voter" | "admin" = "guest") {
  await page.route("**/health", (route) =>
    route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({ ok: true }) })
  );
  await page.route("**/api/config", (route) =>
    route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({
        contractAddress: "0xE878B30037ea7D60ac2ca1DcdBEaf484C4B89206",
        chainId: 11155111,
        networkName: "Sepolia Testnet",
        abiVersion: "2.0.0",
        devMode: false,
        voteSubmission: "metamask",
        pinEnabled: true,
      }),
    })
  );
  await page.route("**/api/session/me", (route) =>
    role === "guest"
      ? route.fulfill({ status: 401, contentType: "application/json", body: JSON.stringify({ detail: "Not authenticated" }) })
      : route.fulfill({
          status: 200,
          contentType: "application/json",
          body: JSON.stringify(
            role === "admin"
              ? { authenticated: true, role: "admin", sub: "admin1", full_name: "EA Officer" }
              : { authenticated: true, role: "voter", sub: "RHD698", full_name: "Test Voter" }
          ),
        })
  );
  await page.route("**/api/election/public-stats", (route) =>
    route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({ open_elections: 1, registered_voters: 12, published_results: 2 }),
    })
  );
  await page.route("**/api/election/public-key", (route) =>
    route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({ n: "1234567890123456789012345678901234567890", g: "1234567890123456789012345678901234567891" }),
    })
  );
  await page.route("**/api/election/admin/overview", (route) =>
    route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({
        registered_voters_count: 2,
        votes_cast_count: 1,
        voters: [],
        audit_logs: [
          { id: 1, voter_id: "admin1", action: "ELECTION_CREATED", result: "SUCCESS", reason: "Campus", timestamp: "2026-12-14T20:30:00Z" },
        ],
      }),
    })
  );
  await page.route("**/api/election/list*", (route) =>
    route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify([
        {
          id: 1,
          onchain_id: 1,
          title: "Student Council 2026",
          state: "Open",
          end_time: "2026-12-20T20:30:00Z",
          positions: [{ id: 1, onchain_position_id: 1, name: "President", candidates: ["Alice", "Bob"] }],
        },
      ]),
    })
  );
  await page.route("**/api/election/public-results", (route) =>
    route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify([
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
          tally_hash: "0x" + "a".repeat(64),
          publish_tx_hash: "0x" + "b".repeat(64),
          published_at: "2026-12-14T20:30:00Z",
          end_time: "2026-12-14T20:29:00Z",
          positions: [
            { id: 1, onchain_position_id: 1, name: "President", candidates: ["Alice", "Bob"], tally_counts: [8, 4], tally_hash: "0x" + "a".repeat(64) },
          ],
        },
      ]),
    })
  );
}

test.describe("Layout, Responsive Breakpoints, Themes, Languages & Axe QA", () => {
  for (const width of NARROW_WIDTHS) {
    test(`voter ballot header with connected wallet has no overlap/overflow at ${width}px in en/te/hi`, async ({ page }) => {
      await page.setViewportSize({ width, height: 800 });
      await page.addInitScript(() => {
        (window as unknown as { ethereum?: unknown }).ethereum = {
          request: async ({ method }: { method: string }) => {
            if (method === "eth_requestAccounts" || method === "eth_accounts") {
              return ["0x5Cd2cfF6d2B4b25fA2AaBc6BfA819A3c6ACf8500"];
            }
            if (method === "eth_chainId") return "0xaa36a7";
            return null;
          },
        };
      });
      await mockCommonApis(page, "voter");
      await page.goto("/ballot");
      await page.waitForSelector(".vv-header");

      // Connect MetaMask via UserMenu or header chip
      const walletChip = page.locator(".vv-wallet-chip");
      if (await walletChip.isVisible()) {
        await walletChip.click();
      } else {
        await page.getByRole("button", { name: /user menu/i }).click();
        await page.locator(".vv-usermenu-connect-btn").click();
      }
      await page.waitForSelector(".vv-avatar-dot");

      for (const lang of ["en", "te", "hi"]) {
        await page.selectOption(".vv-lang-select", lang);
        await page.waitForTimeout(120);
        const metrics = await page.evaluate(() => {
          const docOverflow = document.documentElement.scrollWidth > window.innerWidth;
          const header = document.querySelector(".vv-header")!.getBoundingClientRect();
          const brand = document.querySelector(".vv-brand")!.getBoundingClientRect();
          const nav = document.querySelector(".vv-nav")!.getBoundingClientRect();
          return {
            docOverflow,
            headerHeight: Math.round(header.height),
            brandWidth: Math.round(brand.width),
            brandOverlapped: brand.right > nav.left + 1,
          };
        });
        expect(metrics.docOverflow, `Overflow at ${width}px (${lang})`).toBe(false);
        expect(metrics.brandWidth).toBeGreaterThanOrEqual(24);
        expect(metrics.brandOverlapped, `Brand overlapped at ${width}px (${lang})`).toBe(false);
        expect(metrics.headerHeight).toBeLessThanOrEqual(68);
      }
    });
  }

  for (const width of BREAKPOINTS) {
    for (const theme of THEMES) {
      test(`voter ballot screenshot & no overflow at ${width}px (${theme})`, async ({ page }) => {
        await page.setViewportSize({ width, height: 844 });
        await page.addInitScript((t) => {
          window.localStorage.setItem("votevault_theme", t);
        }, theme);
        await mockCommonApis(page, "voter");
        await page.goto("/ballot");
        await page.waitForSelector(".vv-header");
        await page.getByText("Student Council 2026").waitFor({ state: "visible" });
        await page.waitForTimeout(120);

        const overflow = await page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth);
        expect(overflow).toBe(false);

        await page.screenshot({
          path: path.join(SCREENSHOT_DIR, `voter_${width}_${theme}.png`),
          fullPage: false,
        });
      });

      test(`admin dashboard screenshot & no overflow at ${width}px (${theme})`, async ({ page }) => {
        await page.setViewportSize({ width, height: 844 });
        await page.addInitScript((t) => {
          window.localStorage.setItem("votevault_theme", t);
        }, theme);
        await mockCommonApis(page, "admin");
        await page.goto("/admin");
        await page.waitForSelector(".vv-header");
        await page.getByText("Student Council 2026").waitFor({ state: "visible" });
        await page.waitForTimeout(120);

        const overflow = await page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth);
        expect(overflow).toBe(false);

        await page.screenshot({
          path: path.join(SCREENSHOT_DIR, `admin_${width}_${theme}.png`),
          fullPage: false,
        });
      });
    }
  }

  test("keyboard walkthrough of header, UserMenu, and mobile drawer", async ({ page }) => {
    await page.setViewportSize({ width: 390, height: 844 });
    await mockCommonApis(page, "voter");
    await page.goto("/ballot");

    const menuTrigger = page.getByRole("button", { name: /user menu/i });
    await menuTrigger.focus();
    await page.keyboard.press("Enter");
    await expect(page.getByRole("menu")).toBeVisible();
    await page.keyboard.press("Escape");
    await expect(page.getByRole("menu")).toBeHidden();
    await expect(menuTrigger).toBeFocused();

    const hamburger = page.locator(".vv-mobile-menu-btn");
    await hamburger.focus();
    await page.keyboard.press("Enter");
    await expect(page.locator(".vv-sidebar--mobile-open")).toBeVisible();
    await page.keyboard.press("Escape");
    await expect(page.locator(".vv-sidebar--mobile-open")).toBeHidden();
    await expect(hamburger).toBeFocused();
  });

  test("axe accessibility audit on public, results, voter ballot, and admin pages", async ({ page }) => {
    await page.setViewportSize({ width: 1280, height: 800 });
    await mockCommonApis(page, "guest");
    for (const route of ["/", "/results", "/voter", "/admin/login"]) {
      await page.goto(route);
      await page.waitForSelector(".vv-header");
      const results = await new AxeBuilder({ page }).analyze();
      const serious = results.violations.filter((v) => v.impact === "critical" || v.impact === "serious");
      expect(serious, `Axe violations on ${route}: ${JSON.stringify(serious.map((s) => s.id))}`).toEqual([]);
    }

    await page.unrouteAll();
    await mockCommonApis(page, "voter");
    await page.goto("/ballot");
    await page.waitForSelector(".vv-header");
    const voterAxe = await new AxeBuilder({ page }).analyze();
    expect(voterAxe.violations.filter((v) => v.impact === "critical" || v.impact === "serious")).toEqual([]);

    await page.unrouteAll();
    await mockCommonApis(page, "admin");
    await page.goto("/admin");
    await page.waitForSelector(".vv-header");
    const adminAxe = await new AxeBuilder({ page }).analyze();
    expect(adminAxe.violations.filter((v) => v.impact === "critical" || v.impact === "serious")).toEqual([]);
  });
});
