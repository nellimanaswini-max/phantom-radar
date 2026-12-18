import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { afterEach, describe, expect, it, vi } from "vitest";
import { getDataProvider, getDataSource } from "@/lib/data";
import { demoProvider } from "@/lib/data/demo";
import { localProvider } from "@/lib/data/local";
import {
  CandidateDetailSchema,
  DailyListResponseSchema,
  ImpactResponseSchema,
  MAX_DAILY_LIST_ROWS,
  SkuSeriesResponseSchema,
  StoreShelfResponseSchema,
  StoresResponseSchema,
} from "@/lib/data/schemas";

describe("DemoDataProvider offline synthetic contract", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("selects demoProvider for NEXT_PUBLIC_DATA_SOURCE=demo", () => {
    expect(getDataSource("demo")).toBe("demo");
    expect(getDataProvider("demo")).toBe(demoProvider);
    expect(demoProvider.source).toBe("demo");
  });

  it("serves valid Zod payloads with <= 20 rows and zero network calls", async () => {
    const fetchSpy = vi.spyOn(globalThis, "fetch");

    const storesRes = StoresResponseSchema.parse(
      await demoProvider.listStores(),
    );
    expect(storesRes.source).toBe("demo");
    expect(storesRes.stores.length).toBeGreaterThanOrEqual(3);

    for (const store of storesRes.stores) {
      const latestDate =
        store.available_dates[store.available_dates.length - 1];
      const listA = DailyListResponseSchema.parse(
        await demoProvider.dailyList(store.store_id, latestDate),
      );
      const listB = DailyListResponseSchema.parse(
        await demoProvider.dailyList(store.store_id, latestDate),
      );

      expect(listA).toEqual(listB);
      expect(listA.source).toBe("demo");
      expect(listA.is_synthetic).toBe(true);
      expect(listA.items.length).toBeGreaterThan(0);
      expect(listA.items.length).toBeLessThanOrEqual(MAX_DAILY_LIST_ROWS);
      for (const item of listA.items) {
        expect(item.source).toBe("demo");
      }
    }

    const firstList = await demoProvider.dailyList(
      storesRes.stores[0].store_id,
    );
    const firstItem = firstList.items[0];
    const detail = CandidateDetailSchema.parse(
      await demoProvider.candidate(firstItem.candidate_id),
    );
    expect(detail.source).toBe("demo");
    expect(detail.is_synthetic).toBe(true);

    const series = SkuSeriesResponseSchema.parse(
      await demoProvider.skuSeries(
        storesRes.stores[0].store_id,
        firstItem.sku_id,
        28,
      ),
    );
    expect(series.series_source).toBe("demo");
    expect(series.points.length).toBe(28);

    const shelf = StoreShelfResponseSchema.parse(
      await demoProvider.storeShelf(storesRes.stores[0].store_id),
    );
    expect(shelf.source).toBe("demo");
    expect(shelf.is_synthetic).toBe(true);
    expect(shelf.items.length).toBe(800);
    expect(shelf.flagged_count).toBeLessThanOrEqual(MAX_DAILY_LIST_ROWS);

    const impact = ImpactResponseSchema.parse(await demoProvider.impact());
    expect(impact.source).toBe("demo");
    expect(impact.is_synthetic).toBe(true);

    expect(fetchSpy).not.toHaveBeenCalled();
  });

  it("throws a clear actionable error when local JSON files are missing", async () => {
    const originalCwd = process.cwd();
    const emptyDir = fs.mkdtempSync(
      path.join(os.tmpdir(), "pr-missing-local-"),
    );
    try {
      process.chdir(emptyDir);
      await expect(localProvider.listStores()).rejects.toThrow(
        /Local data file not found/,
      );
    } finally {
      process.chdir(originalCwd);
      fs.rmSync(emptyDir, { recursive: true, force: true });
    }
  });
});
