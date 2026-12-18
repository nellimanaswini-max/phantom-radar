import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { afterAll, beforeAll, describe, expect, it } from "vitest";
import { getDataProvider, getDataSource } from "@/lib/data";
import { fixturesProvider } from "@/lib/data/fixtures";
import { localProvider } from "@/lib/data/local";
import type { PredictedType } from "@/lib/data/schemas";

describe("FixturesDataProvider contract", () => {
  it("covers at least 3 stores, 28 days, and all predicted_type values deterministically", async () => {
    const storesRes = await fixturesProvider.listStores();
    expect(storesRes.source).toBe("fixtures");
    expect(storesRes.stores.length).toBeGreaterThanOrEqual(3);

    const seenTypes = new Set<PredictedType>();
    for (const store of storesRes.stores) {
      expect(store.available_dates.length).toBeGreaterThanOrEqual(28);
      const listA = await fixturesProvider.dailyList(
        store.store_id,
        store.available_dates[store.available_dates.length - 1],
      );
      const listB = await fixturesProvider.dailyList(
        store.store_id,
        store.available_dates[store.available_dates.length - 1],
      );

      expect(listA.items.length).toBe(20);
      expect(listA).toEqual(listB);

      for (let i = 0; i < listA.items.length; i += 1) {
        seenTypes.add(listA.items[i].predicted_type);
        expect(listA.items[i].on_hand).not.toBeNull();
        expect(listA.items[i].onset_most_likely).not.toBeNull();
        if (i > 0) {
          expect(listA.items[i].rank).toBeGreaterThanOrEqual(
            listA.items[i - 1].rank,
          );
        }
      }
    }

    expect(seenTypes).toEqual(
      new Set<PredictedType>(["phantom", "misplaced", "delisted", ""]),
    );
  });

  it("returns candidate detail, 28d sku series with expected_units, and synthetic impact summary", async () => {
    const list = await fixturesProvider.dailyList("FX-STR-01", "2026-09-30");
    const first = list.items[0];
    const detail = await fixturesProvider.candidate(first.candidate_id);
    expect(detail.candidate_id).toBe(first.candidate_id);
    expect(detail.evidence.silent_days).toBeGreaterThanOrEqual(0);
    expect(detail.cause_hypotheses.length).toBeGreaterThan(0);
    expect(detail.is_synthetic).toBe(true);

    const series = await fixturesProvider.skuSeries(
      "FX-STR-01",
      first.sku_id,
      28,
    );
    expect(series.points.length).toBe(28);
    expect(series.points[0].expected_units).not.toBeNull();
    expect(series.onset_window).not.toBeNull();
    expect(series.series_source).toBe("fixtures");
    expect(series.fallback_notice).toBeNull();

    const impact = await fixturesProvider.impact();
    expect(impact.is_synthetic).toBe(true);
    expect(impact.tagged_inputs.length).toBeGreaterThan(0);

    const shelf = await fixturesProvider.storeShelf("FX-STR-01");
    expect(shelf.items.length).toBe(800);
    expect(shelf.flagged_count).toBe(20);
    expect(shelf.filler_source).toBe("synthetic_filler");
    expect(shelf.items.slice(0, 20).every((s) => s.rank !== null)).toBe(true);
    await expect(
      fixturesProvider.storeShelf("UNKNOWN-STORE-999"),
    ).rejects.toThrow(/Unknown store id/);
  });

  it("defaults NEXT_PUBLIC_DATA_SOURCE to fixtures and switches cleanly", () => {
    expect(getDataSource(undefined)).toBe("fixtures");
    expect(getDataSource("unknown")).toBe("fixtures");
    expect(getDataSource("local")).toBe("local");
    expect(getDataSource("demo")).toBe("demo");
    expect(getDataProvider("fixtures").source).toBe("fixtures");
    expect(getDataProvider("local").source).toBe("local");
    expect(getDataProvider("demo").source).toBe("demo");
  });
});

describe("LocalDataProvider contract (temp static bundle)", () => {
  let tmpDir: string;
  let originalCwd: string;

  beforeAll(() => {
    originalCwd = process.cwd();
    tmpDir = fs.mkdtempSync(path.join(os.tmpdir(), "pr-local-data-test-"));
    const localDataDir = path.join(tmpDir, "public", "local-data");
    fs.mkdirSync(path.join(localDataDir, "daily"), { recursive: true });

    fs.writeFileSync(
      path.join(localDataDir, "manifest.json"),
      JSON.stringify({
        source: "local",
        has_raw_series: false,
        generated_at_utc: "2026-12-18T00:00:00Z",
        store_count: 1,
        row_count: 22,
      }),
    );

    fs.writeFileSync(
      path.join(localDataDir, "stores.json"),
      JSON.stringify({
        source: "local",
        stores: [
          {
            store_id: "STR-TEST",
            store_name: "Test Saffron STR-TEST",
            store_format: "Hyper",
            region: "South",
            city_tier: null,
            label_split: "test_hidden",
            available_dates: ["2026-09-03"],
          },
        ],
      }),
    );

    // Intentionally supply 22 unordered rows to prove LocalDataProvider enforces <= 20 & stable order
    const rows = Array.from({ length: 22 }, (_, i) => ({
      candidate_id: `2026-09-03::STR-TEST::SKU-${String(22 - i).padStart(3, "0")}`,
      date: "2026-09-03",
      store_id: "STR-TEST",
      sku_id: `SKU-${String(22 - i).padStart(3, "0")}`,
      rank: Math.min(20, 22 - i),
      confidence: 0.8 - i * 0.02,
      reason: "0 sales for 10d with 8 frozen on hand (~1.2/d, ~12.0 lost)",
      predicted_type:
        i === 0 ? "phantom" : i === 1 ? "misplaced" : i === 2 ? "delisted" : "",
      is_hypothesis: i === 1,
      sku_name: null,
      category: null,
      silent_days: 10,
      on_hand: 8,
      expected_daily_rate: 1.2,
      estimated_lost_units: 12.0,
      onset_earliest: null,
      onset_most_likely: null,
      onset_latest: null,
      cause_hypothesis: null,
      source: "local",
    }));

    fs.writeFileSync(
      path.join(localDataDir, "daily", "STR-TEST.json"),
      JSON.stringify({
        store_id: "STR-TEST",
        available_dates: ["2026-09-03"],
        by_date: { "2026-09-03": rows },
      }),
    );

    fs.writeFileSync(
      path.join(localDataDir, "impact.json"),
      JSON.stringify({
        dataset_name: "Local test dataset",
        dataset_sha256: "test-sha",
        source: "local",
        is_synthetic: true,
        tagged_inputs: [
          {
            name: "p20",
            label: "Precision@20",
            value: 0.5,
            unit: "fraction",
            tag: "DATA",
            source: "test",
          },
        ],
        dev_stores_summary: {
          scope_label: "13 dev stores",
          n_stores: 13,
          uses_store_similarity_assumption: false,
          episodes_caught: 100,
          recovered_margin_inr: 10000,
          verification_cost_inr: 5000,
          net_recovered_inr: 5000,
          roi_multiple: 2,
        },
        chain_scaled_summary: {
          scope_label: "25 stores",
          n_stores: 25,
          uses_store_similarity_assumption: true,
          episodes_caught: 200,
          recovered_margin_inr: 20000,
          verification_cost_inr: 10000,
          net_recovered_inr: 10000,
          roi_multiple: 2,
        },
        methodology_notes: ["Test note"],
      }),
    );
  });

  afterAll(() => {
    process.chdir(originalCwd);
    fs.rmSync(tmpDir, { recursive: true, force: true });
  });

  it("reads stores, caps dailyList at 20 stably, parses candidate, and falls back to fixture series", async () => {
    process.chdir(tmpDir);
    const stores = await localProvider.listStores();
    expect(stores.source).toBe("local");
    expect(stores.stores[0].store_id).toBe("STR-TEST");

    const list = await localProvider.dailyList("STR-TEST", "2026-09-03");
    expect(list.items.length).toBe(20);
    expect(list.items[0].rank).toBe(1);
    expect(list.items[0].sku_id).toBe("SKU-001");

    const cand = await localProvider.candidate(list.items[0].candidate_id);
    expect(cand.evidence.silent_days).toBe(10);
    expect(cand.evidence.on_hand).toBe(8);
    expect(cand.onset_most_likely).toBeNull();

    const series = await localProvider.skuSeries("STR-TEST", "SKU-001", 28);
    expect(series.series_source).toBe("fixtures_fallback");
    expect(series.fallback_notice).toContain("data/raw");
    expect(series.points.length).toBe(28);

    const impact = await localProvider.impact();
    expect(impact.source).toBe("local");

    const shelf = await localProvider.storeShelf("STR-TEST");
    expect(shelf.items.length).toBe(800);
    expect(shelf.flagged_count).toBe(20);
    expect(shelf.filler_source).toBe("synthetic_filler");
    expect(shelf.filler_notice).toContain("synthetic filler");
    await expect(localProvider.storeShelf("NON-EXISTENT")).rejects.toThrow(
      /Unknown store id/,
    );
  });
});
