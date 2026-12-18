import { expect, test } from "@playwright/test";

test.describe("Today's 20, SKU drawer chart, verdicts & Fix card", () => {
  test("lists <= 20 rows, opens SKU chart drawer, logs verdicts and Fix card", async ({
    page,
  }) => {
    const consoleErrors: string[] = [];
    const pageErrors: string[] = [];
    page.on("console", (msg) => {
      if (msg.type() === "error") consoleErrors.push(msg.text());
    });
    page.on("pageerror", (err) => pageErrors.push(err.message));

    await page.goto("/stores/FX-STR-01/today");

    await expect(page.getByRole("heading", { level: 1 })).toContainText(
      "FX-STR-01",
    );
    await expect(page.locator("body")).toContainText("20/20");
    const rows = page.getByTestId("price-tag-row");
    await expect(rows.first()).toBeVisible();
    const initialCount = await rows.count();
    expect(initialCount).toBeGreaterThan(0);
    expect(initialCount).toBeLessThanOrEqual(20);

    // Open first SKU drawer via Inspect SKU button
    await rows
      .first()
      .getByRole("button", { name: /Inspect/i })
      .click();
    await expect(page).toHaveURL(/\?sku=/);

    const drawer = page.getByTestId("sku-detail-drawer");
    await expect(drawer).toBeVisible();
    await expect(drawer.getByTestId("sku-sales-stock-chart")).toBeVisible();
    await expect(drawer.locator("canvas")).toBeVisible();

    // Accessible data-table toggle works
    await drawer.getByRole("button", { name: "Data table view" }).click();
    await expect(drawer.locator("table")).toBeVisible();
    await drawer.getByRole("button", { name: "Chart view" }).click();
    await expect(drawer.locator("canvas")).toBeVisible();

    // Log "Not a Phantom" updates list & append-only log
    await drawer.getByRole("button", { name: "Not a Phantom" }).click();
    await expect(rows.first()).toContainText("NOT A PHANTOM");

    // Log "Confirmed Phantom" opens Fix Card & appends second entry
    await drawer.getByRole("button", { name: "Confirmed Phantom" }).click();
    const fixCard = drawer.getByTestId("fix-card");
    await expect(fixCard).toBeVisible();
    await expect(fixCard).toContainText("ASSUMPTION");
    await expect(fixCard).toContainText("After: 0 units");

    // Escape closes the drawer
    await page.keyboard.press("Escape");
    await expect(drawer).toBeHidden();

    // Append-only log shows 2 recorded entries
    const log = page.getByTestId("verdict-history-log");
    await expect(log.locator("li")).toHaveCount(2);

    // Confidence floor triggers empty-slot message
    await page.getByRole("combobox", { name: "Confidence floor" }).click();
    await page.getByRole("option", { name: /50% score floor/ }).click();
    await expect(page.locator("body")).toContainText(
      /Only \d+ items? met the confidence floor today/,
    );

    expect(consoleErrors).toEqual([]);
    expect(pageErrors).toEqual([]);
  });

  test("pans and zooms ECharts on emulated phone (390x844) with zero horizontal scroll", async ({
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

    await page.goto("/stores/FX-STR-01/today");
    const rows = page.getByTestId("price-tag-row");
    await expect(rows.first()).toBeVisible();
    const rowCount = await rows.count();
    expect(rowCount).toBeGreaterThan(0);
    expect(rowCount).toBeLessThanOrEqual(20);

    // Check zero horizontal overflow at 390px on list view
    const overflowList = await page.evaluate(() => ({
      scrollWidth: document.documentElement.scrollWidth,
      innerWidth: window.innerWidth,
    }));
    expect(overflowList.scrollWidth).toBeLessThanOrEqual(
      overflowList.innerWidth,
    );

    // Open drawer and verify chart pan/zoom interactions on phone
    await rows
      .first()
      .getByRole("button", { name: /Inspect/i })
      .click();
    const chartBox = await page
      .getByTestId("sku-sales-stock-chart")
      .boundingBox();
    expect(chartBox).not.toBeNull();

    if (chartBox) {
      const cx = chartBox.x + chartBox.width * 0.5;
      const cy = chartBox.y + chartBox.height * 0.45;
      // Touch tap + swipe pan + mouse wheel zoom
      await page.touchscreen.tap(cx, cy);
      await page.mouse.move(cx, cy);
      await page.mouse.wheel(0, -160);
      await page.mouse.down();
      await page.mouse.move(cx - 50, cy, { steps: 5 });
      await page.mouse.up();
    }

    await expect(
      page.getByTestId("sku-sales-stock-chart").locator("canvas"),
    ).toBeVisible();
    expect(consoleErrors).toEqual([]);
    await context.close();
  });
});
