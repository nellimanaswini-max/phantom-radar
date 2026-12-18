import { expect, test } from "@playwright/test";

declare global {
  interface Window {
    __PR_TEST_CANVAS_REF__?: Element | null;
  }
}

test.describe("Persistent 3D Stage (/stage-lab)", () => {
  test("loads with zero console errors across all tiers, downgrades, stops frames when idle, and persists canvas node", async ({
    page,
  }) => {
    const consoleErrors: string[] = [];
    const pageErrors: string[] = [];
    page.on("console", (msg) => {
      if (msg.type() === "error") consoleErrors.push(msg.text());
    });
    page.on("pageerror", (err) => pageErrors.push(err.message));

    await page.goto("/stage-lab");
    await expect(page.getByRole("heading", { level: 1 })).toContainText(
      "Shadow Shelf Stage",
    );

    // Wait for dynamic StageCanvas to mount
    const canvas = page.getByTestId("persistent-stage-canvas");
    await expect(canvas).toBeAttached();

    // Verify debug overlay opens via D key
    await page.keyboard.press("d");
    await expect(page.getByTestId("stage-debug-panel")).toBeVisible();
    await page.keyboard.press("d");
    await expect(page.getByTestId("stage-debug-panel")).toBeHidden();

    // Force each active tier via debug hook
    for (const tier of ["high", "medium", "low"] as const) {
      await page.evaluate((t) => window.__PR_STAGE_DEBUG__?.setTier(t), tier);
      await page.waitForTimeout(150);
      const st = await page.evaluate(() =>
        window.__PR_STAGE_DEBUG__?.getState(),
      );
      expect(st?.tier).toBe(tier);
      expect(st?.active).toBe(true);
    }

    // Wait for damping to settle and verify frames stop advancing when idle
    await page.waitForTimeout(900);
    const snap1 = await page.evaluate(() =>
      window.__PR_STAGE_DEBUG__?.getState(),
    );
    await page.waitForTimeout(450);
    const snap2 = await page.evaluate(() =>
      window.__PR_STAGE_DEBUG__?.getState(),
    );
    expect(snap1?.frameCount).toBeGreaterThan(0);
    expect(snap2?.frameCount).toBe(snap1?.frameCount);

    // Test downgrade helper
    const downgraded = await page.evaluate(() => {
      window.__PR_STAGE_DEBUG__?.setTier("high");
      return window.__PR_STAGE_DEBUG__?.simulateSlowFrames();
    });
    expect(downgraded).toBe("medium");

    // Capture exact DOM node reference of the canvas before navigating away
    await page.evaluate(() => {
      window.__PR_TEST_CANVAS_REF__ = document.querySelector(
        '[data-testid="persistent-stage-canvas"]',
      );
    });

    // Navigate to Today's 20 -> canvas stays mounted (same node), hidden in Quiet Mode, zero rendering
    await page.getByRole("link", { name: /Open Today's 20/i }).click();
    await expect(page).toHaveURL(/\/stores\/FX-STR-01\/today$/);
    await expect(page.getByTestId("price-tag-row").first()).toBeVisible();

    const todayFramesA = await page.evaluate(() => ({
      sameNode:
        window.__PR_TEST_CANVAS_REF__ ===
        document.querySelector('[data-testid="persistent-stage-canvas"]'),
      state: window.__PR_STAGE_DEBUG__?.getState(),
    }));
    expect(todayFramesA.sameNode).toBe(true);
    expect(todayFramesA.state?.active).toBe(false);

    await page.waitForTimeout(300);
    const todayFramesB = await page.evaluate(() =>
      window.__PR_STAGE_DEBUG__?.getState(),
    );
    expect(todayFramesB?.frameCount).toBe(todayFramesA.state?.frameCount);

    // Navigate via SPA back link to `/stores` (Quiet Mode) -> still the exact same <canvas> DOM node
    await page.getByRole("link", { name: "Today Preview" }).click();
    await expect(page).toHaveURL(/\/stores$/);
    const sameAfterHome = await page.evaluate(
      () =>
        window.__PR_TEST_CANVAS_REF__ ===
        document.querySelector('[data-testid="persistent-stage-canvas"]'),
    );
    expect(sameAfterHome).toBe(true);

    // Switch to static tier on /stage-lab -> NO canvas in DOM, 2D static poster visible
    await page.goto("/stage-lab");
    await page.evaluate(() => window.__PR_STAGE_DEBUG__?.setTier("static"));
    await expect(page.getByTestId("stage-static-poster")).toBeVisible();
    await expect(
      page.locator('[data-testid="persistent-stage-canvas"]'),
    ).toHaveCount(0);

    expect(consoleErrors).toEqual([]);
    expect(pageErrors).toEqual([]);
  });
});
