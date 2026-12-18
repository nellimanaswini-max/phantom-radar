import { expect, test } from "@playwright/test";

test.describe("App shell and daily preview", () => {
  test("renders shell, 20 price-tag items, switches stores, and navigates to /skeleton", async ({
    page,
  }) => {
    const errors: string[] = [];
    page.on("pageerror", (err) => errors.push(err.message));

    await page.goto("/stores");

    await expect(page.locator("header")).toBeVisible();
    await expect(page.getByRole("heading", { level: 1 })).toContainText(
      "FX-STR-01",
    );

    // Proves 20 items render on initial store
    const rows = page.getByTestId("price-tag-row");
    await expect(rows).toHaveCount(20);

    // Switch store via Radix Select store switcher
    const storeTrigger = page.getByRole("combobox", { name: "Select store" });
    await storeTrigger.click();
    await page.getByRole("option", { name: /FX-STR-02/ }).click();

    await expect(page.getByRole("heading", { level: 1 })).toContainText(
      "FX-STR-02",
    );
    await expect(rows).toHaveCount(20);

    // Cosmetic "viewing as" selector updates indicator without hiding data
    const roleTrigger = page.getByRole("combobox", {
      name: /Demo viewing role/i,
    });
    await roleTrigger.click();
    await page.getByRole("option", { name: /Regional Analyst/ }).click();
    await expect(page.locator("header")).toContainText("Regional Analyst");

    // Existing /skeleton route remains reachable and lists 20 rows
    await page.getByRole("link", { name: "Shelf Table" }).click();
    await expect(page).toHaveURL(/\/skeleton$/);
    await expect(page.locator("tbody tr")).toHaveCount(20);

    expect(errors).toEqual([]);
  });

  test("has zero horizontal scroll at 390x844 mobile viewport", async ({
    page,
  }) => {
    await page.setViewportSize({ width: 390, height: 844 });
    await page.goto("/stores");

    const rows = page.getByTestId("price-tag-row");
    await expect(rows).toHaveCount(20);

    const overflow = await page.evaluate(() => ({
      scrollWidth: document.documentElement.scrollWidth,
      innerWidth: window.innerWidth,
    }));
    expect(overflow.scrollWidth).toBeLessThanOrEqual(overflow.innerWidth);
  });
});
