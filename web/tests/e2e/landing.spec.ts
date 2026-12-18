import fs from "node:fs";
import path from "node:path";
import { expect, test } from "@playwright/test";

const SCREENS_DIR = path.resolve(
  __dirname,
  "../../../reports/screens/landing-acts",
);

test.describe("9-Act Scroll Story Landing (/)", () => {
  test("scrolls all 9 acts with zero console errors across all tiers, inspects synthetic price-tag, and opens Today page", async ({
    page,
  }) => {
    const consoleErrors: string[] = [];
    const pageErrors: string[] = [];
    page.on("console", (msg) => {
      if (msg.type() === "error") consoleErrors.push(msg.text());
    });
    page.on("pageerror", (err) => pageErrors.push(err.message));

    await page.setViewportSize({ width: 1440, height: 900 });
    await page.goto("/", { waitUntil: "networkidle" });

    await expect(page.getByRole("heading", { level: 1 })).toContainText(
      "customers cannot buy",
    );

    const canvas = page.getByTestId("persistent-stage-canvas");
    await expect(canvas).toBeAttached();

    fs.mkdirSync(SCREENS_DIR, { recursive: true });

    // Exercise each quality tier without console errors
    for (const tier of ["high", "medium", "low"] as const) {
      await page.evaluate((t) => window.__PR_STAGE_DEBUG__?.setTier(t), tier);
      await page.waitForTimeout(120);
      const st = await page.evaluate(() =>
        window.__PR_STAGE_DEBUG__?.getState(),
      );
      expect(st?.tier).toBe(tier);
      expect(st?.active).toBe(true);
    }

    // Set high tier for desktop scroll capture across every act (Act 0 .. Act 8)
    await page.evaluate(() => window.__PR_STAGE_DEBUG__?.setTier("high"));
    await page.waitForTimeout(200);

    for (let i = 0; i <= 8; i += 1) {
      const actEl = page.getByTestId(`landing-act-${i}`);
      await actEl.scrollIntoViewIfNeeded();
      await page.waitForTimeout(220);
      await expect(actEl).toBeVisible();
      if (process.env.CAPTURE_LANDING_SCREENS === "1") {
        await page.screenshot({
          path: path.join(SCREENS_DIR, `act-${i}-1440x900.png`),
          fullPage: false,
        });
      }
    }

    // Verify Act 5 hero synthetic price-tag card updates on preset box tap
    await page.getByTestId("landing-act-5").scrollIntoViewIfNeeded();
    const tagCard = page.getByTestId("landing-price-tag-card");
    await expect(tagCard).toBeVisible();
    await page.getByRole("button", { name: /FX-SKU-0117/ }).click();
    await expect(tagCard).toContainText("FX-SKU-0117");
    await expect(tagCard).toContainText("SYNTHETIC EXAMPLE");

    // Verify static tier renders designed 2D scroll story with zero canvas
    await page.evaluate(() => window.__PR_STAGE_DEBUG__?.setTier("static"));
    await expect(
      page.getByTestId("landing-static-dissolve-still"),
    ).toBeVisible();
    await expect(
      page.locator('[data-testid="persistent-stage-canvas"]'),
    ).toHaveCount(0);

    // Restore active tier cleanly and click final CTA to Today's 20 of first store
    await page.evaluate(() => window.__PR_STAGE_DEBUG__?.setTier("medium"));
    const finalCta = page.getByTestId("landing-final-cta");
    await finalCta.scrollIntoViewIfNeeded();
    await finalCta.click();

    await expect(page).toHaveURL(/\/stores\/FX-STR-01\/today$/);
    await expect(page.getByTestId("price-tag-row").first()).toBeVisible();

    expect(consoleErrors).toEqual([]);
    expect(pageErrors).toEqual([]);
  });

  test("scrolls cleanly on mobile 390x844 with zero horizontal scroll or console errors", async ({
    browser,
  }) => {
    const context = await browser.newContext({
      viewport: { width: 390, height: 844 },
      hasTouch: true,
      isMobile: true,
    });
    const page = await context.newPage();

    const consoleErrors: string[] = [];
    const pageErrors: string[] = [];
    page.on("console", (msg) => {
      if (msg.type() === "error") consoleErrors.push(msg.text());
    });
    page.on("pageerror", (err) => pageErrors.push(err.message));

    await page.goto("/", { waitUntil: "networkidle" });
    await expect(page.getByRole("heading", { level: 1 })).toBeVisible();

    fs.mkdirSync(SCREENS_DIR, { recursive: true });

    for (let i = 0; i <= 8; i += 1) {
      const actEl = page.getByTestId(`landing-act-${i}`);
      await actEl.scrollIntoViewIfNeeded();
      await page.waitForTimeout(160);
      await expect(actEl).toBeVisible();
      if (process.env.CAPTURE_LANDING_SCREENS === "1") {
        await page.screenshot({
          path: path.join(SCREENS_DIR, `act-${i}-390x844.png`),
          fullPage: false,
        });
      }
    }

    const overflow = await page.evaluate(() => ({
      scrollWidth: document.documentElement.scrollWidth,
      innerWidth: window.innerWidth,
    }));
    expect(overflow.scrollWidth).toBeLessThanOrEqual(overflow.innerWidth);

    await page.getByTestId("landing-final-cta").click();
    await expect(page).toHaveURL(/\/stores\/FX-STR-01\/today$/);

    expect(consoleErrors).toEqual([]);
    expect(pageErrors).toEqual([]);
    await context.close();
  });
});
