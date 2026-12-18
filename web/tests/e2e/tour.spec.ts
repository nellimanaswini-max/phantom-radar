import { expect, test } from "@playwright/test";

test.describe("Guided Tour (/tour)", () => {
  test("is linked from landing footer (not main nav), keyboard operable, and verifies static tier", async ({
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

    // Tour must NOT be in Primary navigation
    const primaryNavLinks = page.locator(
      'nav[aria-label="Primary navigation"] a',
    );
    await expect(primaryNavLinks.filter({ hasText: /tour/i })).toHaveCount(0);

    // Tour IS linked from footer
    const footerTourLink = page.getByTestId("footer-tour-link");
    await expect(footerTourLink).toBeVisible();
    await footerTourLink.click();

    await expect(page).toHaveURL(/\/tour$/);
    await expect(page.getByRole("heading", { level: 1 })).toContainText(
      "Guided Demo Tour",
    );

    // Keyboard navigation through step tabs
    const step1Tab = page.getByTestId("tour-step-tab-landing");
    await step1Tab.focus();
    await page.keyboard.press("ArrowRight");
    await expect(page.getByTestId("tour-active-spotlight")).toContainText(
      "Store Preview",
    );
    await page.getByTestId("tour-next-button").click();
    await expect(page.getByTestId("tour-active-spotlight")).toContainText(
      "Today's 20",
    );

    // Verify static 2D fallback toggle right inside the tour
    await page.getByTestId("tour-verify-static-tier").click();
    await expect(page.getByTestId("tour-stage-tier")).toContainText(
      "tier=static · static=true",
    );
    await expect(
      page.locator('[data-testid="persistent-stage-canvas"]'),
    ).toHaveCount(0);

    // Open a real screen from the tour step link
    await page.getByTestId("tour-open-today").click();
    await expect(page).toHaveURL(/\/stores\/FX-STR-01\/today$/);
    await expect(page.getByTestId("price-tag-row").first()).toBeVisible();

    expect(consoleErrors).toEqual([]);
    expect(pageErrors).toEqual([]);
  });

  test("works on 390x844 mobile viewport with zero horizontal scroll", async ({
    browser,
  }) => {
    const context = await browser.newContext({
      viewport: { width: 390, height: 844 },
      reducedMotion: "reduce",
      hasTouch: true,
      isMobile: true,
    });
    const page = await context.newPage();

    const consoleErrors: string[] = [];
    page.on("console", (msg) => {
      if (msg.type() === "error") consoleErrors.push(msg.text());
    });

    await page.goto("/tour", { waitUntil: "networkidle" });
    await expect(page.getByTestId("guided-tour-root")).toBeVisible();
    await expect(page.getByTestId("tour-stage-tier")).toContainText(
      "tier=static · static=true",
    );

    const overflow = await page.evaluate(() => ({
      scrollWidth: document.documentElement.scrollWidth,
      innerWidth: window.innerWidth,
    }));
    expect(overflow.scrollWidth).toBeLessThanOrEqual(overflow.innerWidth);
    expect(consoleErrors).toEqual([]);
    await context.close();
  });
});
