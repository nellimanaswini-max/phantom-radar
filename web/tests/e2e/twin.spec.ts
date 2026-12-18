import { expect, test } from "@playwright/test";

test.describe("Store Twin Command Wall (/stores/[id]/twin)", () => {
  test("renders 800-SKU shelf, filters, selects via keyboard into drawer, handles unknown store & all tiers", async ({
    page,
  }) => {
    const consoleErrors: string[] = [];
    const pageErrors: string[] = [];
    page.on("console", (msg) => {
      if (msg.type() === "error") consoleErrors.push(msg.text());
    });
    page.on("pageerror", (err) => pageErrors.push(err.message));

    // Link from Today's 20 reaches Store Twin cleanly
    await page.goto("/stores/FX-STR-01/today", { waitUntil: "networkidle" });
    await page.getByRole("link", { name: /3D Store Twin/i }).click();
    await expect(page).toHaveURL(/\/stores\/FX-STR-01\/twin$/);
    await expect(page.getByRole("heading", { level: 1 })).toContainText(
      "FX-STR-01",
    );

    // Filler label & 800 SKU list visible
    await expect(page.getByTestId("twin-filler-label")).toContainText(
      /SYNTHETIC FILLER|CATALOGUE/i,
    );
    const list = page.getByTestId("twin-accessible-list");
    await expect(list).toBeVisible();
    const initialOptions = page.getByTestId("twin-sku-option");
    await expect(initialOptions).toHaveCount(800);

    // Verify all quality tiers with zero console errors
    for (const tier of ["high", "medium", "low"] as const) {
      await page.evaluate((t) => window.__PR_STAGE_DEBUG__?.setTier(t), tier);
      await page.waitForTimeout(140);
      const st = await page.evaluate(() =>
        window.__PR_STAGE_DEBUG__?.getState(),
      );
      expect(st?.tier).toBe(tier);
      expect(st?.active).toBe(true);
    }

    // Low tier (cap 300) explicitly states how many SKUs are omitted
    await expect(page.getByTestId("twin-cap-notice")).toContainText(
      "500 not drawn",
    );

    // Static tier hides canvas and leaves accessible list primary
    await page.evaluate(() => window.__PR_STAGE_DEBUG__?.setTier("static"));
    await expect(
      page.locator('[data-testid="persistent-stage-canvas"]'),
    ).toHaveCount(0);
    await expect(list).toBeVisible();

    // Restore medium tier cleanly
    await page.evaluate(() => window.__PR_STAGE_DEBUG__?.setTier("medium"));
    await page.waitForTimeout(140);

    // Filter to Phantom Only -> list updates cleanly
    await page.getByRole("combobox", { name: "Filter by shelf state" }).click();
    await page.getByRole("option", { name: "Phantom Only" }).click();
    const filteredCount = await page.getByTestId("twin-sku-option").count();
    expect(filteredCount).toBeGreaterThan(0);
    expect(filteredCount).toBeLessThan(800);

    // Keyboard navigation: focus first option, ArrowDown -> second, Enter opens drawer
    const firstOpt = page.getByTestId("twin-sku-option").first();
    await firstOpt.focus();
    await page.keyboard.press("ArrowDown");
    await page.keyboard.press("Enter");

    await expect(page).toHaveURL(/\?sku=/);
    const drawer = page.getByTestId("sku-detail-drawer");
    await expect(drawer).toBeVisible();
    await expect(drawer.getByTestId("sku-sales-stock-chart")).toBeVisible();
    await page.keyboard.press("Escape");
    await expect(drawer).toBeHidden();

    // Unknown store id shows explicit error state with zero shelf rows
    await page.goto("/stores/UNKNOWN-999/twin", { waitUntil: "networkidle" });
    await expect(page.getByTestId("twin-store-error")).toBeVisible();
    await expect(page.getByTestId("twin-accessible-list")).toHaveCount(0);

    expect(consoleErrors).toEqual([]);
    expect(pageErrors).toEqual([]);
  });

  test("has zero horizontal scroll on 390x844 mobile viewport", async ({
    browser,
  }) => {
    const context = await browser.newContext({
      viewport: { width: 390, height: 844 },
      hasTouch: true,
      isMobile: true,
    });
    const page = await context.newPage();

    const consoleErrors: string[] = [];
    page.on("console", (msg) => {
      if (msg.type() === "error") consoleErrors.push(msg.text());
    });

    await page.goto("/stores/FX-STR-01/twin", { waitUntil: "networkidle" });
    await expect(page.getByTestId("twin-accessible-list")).toBeVisible();

    const overflow = await page.evaluate(() => ({
      scrollWidth: document.documentElement.scrollWidth,
      innerWidth: window.innerWidth,
    }));
    expect(overflow.scrollWidth).toBeLessThanOrEqual(overflow.innerWidth);
    expect(consoleErrors).toEqual([]);
    await context.close();
  });
});
