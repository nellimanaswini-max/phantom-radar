import { expect, test } from "@playwright/test";

test.describe("Offline Demo Mode (NEXT_PUBLIC_DATA_SOURCE=demo)", () => {
  test("shows persistent synthetic offline label, opens every tour screen with zero external requests, and works fully offline", async ({
    page,
    context,
  }) => {
    const consoleErrors: string[] = [];
    const pageErrors: string[] = [];
    const externalRequests: string[] = [];

    page.on("console", (msg) => {
      if (msg.type() === "error") consoleErrors.push(msg.text());
    });
    page.on("pageerror", (err) => pageErrors.push(err.message));

    await context.route("**/*", (route) => {
      const url = route.request().url();
      if (
        url.startsWith("http://127.0.0.1:3100/") ||
        url.startsWith("data:") ||
        url.startsWith("blob:")
      ) {
        return route.continue();
      }
      externalRequests.push(url);
      return route.abort();
    });

    await page.setViewportSize({ width: 1440, height: 900 });
    await page.goto("/tour", { waitUntil: "networkidle" });

    // Persistent demo label visible on /tour
    await expect(
      page.getByText("Demo data: synthetic, offline").first(),
    ).toBeVisible();
    await expect(page.getByTestId("data-source-badge")).toContainText(
      "NEXT_PUBLIC_DATA_SOURCE=demo",
    );

    // Step 1: Landing (/)
    await page.getByTestId("tour-open-landing").click();
    await expect(page).toHaveURL(/\/$/);
    await expect(page.getByRole("heading", { level: 1 })).toContainText(
      "customers cannot buy",
    );
    await expect(
      page.getByText("Demo data: synthetic, offline").first(),
    ).toBeVisible();

    // Footer link returns to /tour
    await page.getByTestId("footer-tour-link").click();
    await expect(page).toHaveURL(/\/tour$/);

    // Step 2: Store Preview (/stores)
    await page.getByTestId("tour-open-store").click();
    await expect(page).toHaveURL(/\/stores$/);
    await expect(page.getByTestId("price-tag-row").first()).toBeVisible();
    await expect(
      page.getByText("Demo data: synthetic, offline").first(),
    ).toBeVisible();

    // Step 3: Today's 20 (/stores/FX-STR-01/today)
    await page.goto("/tour", { waitUntil: "networkidle" });
    await page.getByTestId("tour-open-today").click();
    await expect(page).toHaveURL(/\/stores\/FX-STR-01\/today$/);
    await expect(page.locator("body")).toContainText("20/20");
    const todayRows = page.getByTestId("price-tag-row");
    await expect(todayRows.first()).toBeVisible();
    const rowCount = await todayRows.count();
    expect(rowCount).toBeGreaterThan(0);
    expect(rowCount).toBeLessThanOrEqual(20);
    await expect(
      page.getByText("Demo data: synthetic, offline").first(),
    ).toBeVisible();

    // Step 4: SKU Chart Drawer (/stores/FX-STR-01/today?sku=...)
    await page.goto("/tour", { waitUntil: "networkidle" });
    await page.getByTestId("tour-open-chart").click();
    await expect(page).toHaveURL(/\/stores\/FX-STR-01\/today\?sku=/);
    const drawer = page.getByTestId("sku-detail-drawer");
    await expect(drawer).toBeVisible();
    await expect(drawer.getByTestId("sku-sales-stock-chart")).toBeVisible();

    // Disable network completely (offline: true) and verify interactions still succeed
    await context.setOffline(true);
    await drawer.getByRole("button", { name: "Close SKU detail" }).click();
    await expect(drawer).toBeHidden();
    await page
      .getByRole("button", { name: /Inspect/i })
      .nth(1)
      .click();
    await expect(drawer).toBeVisible();
    await expect(drawer.getByTestId("sku-sales-stock-chart")).toBeVisible();
    await context.setOffline(false);

    // Step 5: Store Twin (/stores/FX-STR-01/twin)
    await page.goto("/tour", { waitUntil: "networkidle" });
    await page.getByTestId("tour-open-twin").click();
    await expect(page).toHaveURL(/\/stores\/FX-STR-01\/twin$/);
    await expect(page.getByTestId("twin-sku-option")).toHaveCount(800);
    await expect(
      page.getByText("Demo data: synthetic, offline").first(),
    ).toBeVisible();

    // Step 6: Verify Static 2D Tier in /tour
    await page.goto("/tour", { waitUntil: "networkidle" });
    await page.getByTestId("tour-verify-static-tier").click();
    await expect(page.getByTestId("tour-stage-tier")).toContainText(
      "tier=static · static=true",
    );
    await expect(page.getByTestId("tour-provenance-box")).toContainText(
      "Demo data: synthetic, offline",
    );

    expect(externalRequests).toEqual([]);
    expect(consoleErrors).toEqual([]);
    expect(pageErrors).toEqual([]);
  });

  test("renders cleanly at 390x844 mobile viewport with zero horizontal scroll and static WebGL fallback", async ({
    browser,
  }) => {
    const context = await browser.newContext({
      viewport: { width: 390, height: 844 },
      reducedMotion: "reduce",
      hasTouch: true,
      isMobile: true,
    });
    const page = await context.newPage();

    // Force WebGL unavailable to confirm static tier works automatically
    await page.addInitScript(() => {
      const orig = HTMLCanvasElement.prototype.getContext;
      HTMLCanvasElement.prototype.getContext = function (
        this: HTMLCanvasElement,
        type: string,
        ...args: unknown[]
      ) {
        if (type.includes("webgl")) return null;
        return orig.apply(this, [type, ...(args as [])] as never);
      } as typeof orig;
    });

    const consoleErrors: string[] = [];
    page.on("console", (msg) => {
      if (msg.type() === "error") consoleErrors.push(msg.text());
    });

    await page.goto("/tour", { waitUntil: "networkidle" });
    await expect(
      page.getByText("Demo data: synthetic, offline").first(),
    ).toBeVisible();
    await expect(page.getByTestId("tour-stage-tier")).toContainText(
      "tier=static · static=true",
    );

    const tourOverflow = await page.evaluate(() => ({
      scrollWidth: document.documentElement.scrollWidth,
      innerWidth: window.innerWidth,
    }));
    expect(tourOverflow.scrollWidth).toBeLessThanOrEqual(
      tourOverflow.innerWidth,
    );

    await page.getByTestId("tour-open-today").click();
    await expect(page).toHaveURL(/\/stores\/FX-STR-01\/today$/);
    await expect(page.getByTestId("price-tag-row").first()).toBeVisible();

    const todayOverflow = await page.evaluate(() => ({
      scrollWidth: document.documentElement.scrollWidth,
      innerWidth: window.innerWidth,
    }));
    expect(todayOverflow.scrollWidth).toBeLessThanOrEqual(
      todayOverflow.innerWidth,
    );

    expect(consoleErrors).toEqual([]);
    await context.close();
  });
});
