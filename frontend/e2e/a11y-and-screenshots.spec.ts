import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";

const ROUTES = ["/", "/register", "/results", "/voter", "/admin/login", "/approver/login", "/help", "/design"];

test.describe("WCAG 2.2 AA Axe Accessibility & Responsive Screenshots", () => {
  for (const theme of ["light", "dark"] as const) {
    for (const route of ROUTES) {
      test(`axe check [${theme}] ${route}`, async ({ page }) => {
        await page.addInitScript((t) => {
          window.localStorage.setItem("votevault_theme", t);
        }, theme);

        await page.route("**/health", (r) => r.fulfill({ json: { status: "ok" } }));
        await page.route("**/api/session/me", (r) => r.fulfill({ status: 401, json: { detail: "No" } }));
        await page.route("**/api/election/public-stats", (r) =>
          r.fulfill({ json: { open_elections_count: 1, registered_voters_count: 12, published_results_count: 1 } })
        );
        await page.route("**/api/election/public-results", (r) => r.fulfill({ json: [] }));

        await page.goto(route);
        await page.waitForLoadState("networkidle");

        const results = await new AxeBuilder({ page })
          .withTags(["wcag2a", "wcag2aa", "wcag21aa", "wcag22aa"])
          .analyze();
        expect(results.violations, `Axe violations on ${route} (${theme})`).toEqual([]);

        if (route === "/") {
          const launcher = page.getByRole("button", { name: "Open help chat" });
          await expect(launcher).toBeVisible();
          await launcher.click();
          const openResults = await new AxeBuilder({ page })
            .withTags(["wcag2a", "wcag2aa", "wcag21aa", "wcag22aa"])
            .analyze();
          expect(openResults.violations, `Axe violations on / with chat open (${theme})`).toEqual([]);
        }
      });
    }
  }

  test("no horizontal overflow on desktop and 390px mobile", async ({ page }) => {
    await page.route("**/health", (r) => r.fulfill({ json: { status: "ok" } }));
    await page.route("**/api/session/me", (r) => r.fulfill({ status: 401, json: { detail: "No" } }));

    for (const vp of [
      { width: 1280, height: 800 },
      { width: 390, height: 844 },
    ]) {
      await page.setViewportSize(vp);
      await page.goto("/");
      await page.waitForLoadState("networkidle");
      const overflow = await page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth);
      expect(overflow, `Horizontal overflow at ${vp.width}px`).toBe(false);
    }
  });

  test("capture light and dark screenshots at desktop and 390px mobile", async ({ page }) => {
    await page.route("**/health", (r) => r.fulfill({ json: { status: "ok" } }));
    await page.route("**/api/session/me", (r) => r.fulfill({ status: 401, json: { detail: "No" } }));

    for (const theme of ["light", "dark"] as const) {
      await page.addInitScript((t) => {
        window.localStorage.setItem("votevault_theme", t);
      }, theme);

      await page.setViewportSize({ width: 1280, height: 800 });
      await page.goto("/");
      await page.waitForLoadState("networkidle");
      await page.screenshot({ path: `e2e/screenshots/landing-${theme}-desktop.png`, fullPage: true });

      await page.setViewportSize({ width: 390, height: 844 });
      await page.goto("/");
      await page.waitForLoadState("networkidle");
      await page.screenshot({ path: `e2e/screenshots/landing-${theme}-mobile390.png`, fullPage: true });
    }
  });
});
