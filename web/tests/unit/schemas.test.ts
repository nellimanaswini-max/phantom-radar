import { describe, expect, it } from "vitest";
import {
  CandidateDetailSchema,
  DailyListResponseSchema,
  ImpactResponseSchema,
  MAX_DAILY_LIST_ROWS,
  MAX_STORE_SHELF_ITEMS,
  SkuSeriesResponseSchema,
  sortDailyItemsStably,
  StoreShelfResponseSchema,
  StoresResponseSchema,
} from "@/lib/data/schemas";
import { filterAndCapStoreShelf } from "@/lib/storeShelf";

const BASE_ITEM = {
  candidate_id: "2026-09-30::FX-STR-01::FX-SKU-001",
  date: "2026-09-30",
  store_id: "FX-STR-01",
  sku_id: "FX-SKU-001",
  rank: 1,
  confidence: 0.75,
  reason: "0 sales for 5d with 12 on hand",
  predicted_type: "phantom" as const,
  is_hypothesis: false,
  sku_name: null,
  category: null,
  silent_days: 5,
  on_hand: 12,
  expected_daily_rate: 1.8,
  estimated_lost_units: 9.0,
  onset_earliest: "2026-09-23",
  onset_most_likely: "2026-09-25",
  onset_latest: "2026-09-26",
  cause_hypothesis: {
    cause: "record_frozen",
    label: "Frozen system stock (hypothesis)",
    evidence: "12 units unchanged for 5d",
    is_hypothesis: true as const,
  },
  source: "fixtures" as const,
};

describe("data layer zod allow-list schemas", () => {
  it("rejects unknown fields on StoresResponseSchema", () => {
    const valid = {
      source: "fixtures",
      stores: [
        {
          store_id: "FX-STR-01",
          store_name: "Fixture Store 01",
          store_format: "Hyper",
          region: "South",
          city_tier: 1,
          label_split: "synthetic",
          available_dates: ["2026-09-30"],
        },
      ],
    };
    expect(() => StoresResponseSchema.parse(valid)).not.toThrow();

    expect(() =>
      StoresResponseSchema.parse({ ...valid, extra_top: true }),
    ).toThrow();

    expect(() =>
      StoresResponseSchema.parse({
        source: "fixtures",
        stores: [{ ...valid.stores[0], leaked_secret: "nope" }],
      }),
    ).toThrow();
  });

  it("caps DailyListResponseSchema at 20 items and rejects unknown fields", () => {
    const makeItem = (idx: number) => ({
      ...BASE_ITEM,
      candidate_id: `2026-09-30::FX-STR-01::FX-SKU-${String(idx).padStart(3, "0")}`,
      sku_id: `FX-SKU-${String(idx).padStart(3, "0")}`,
      rank: Math.min(20, idx),
    });

    const twenty = Array.from({ length: 20 }, (_, i) => makeItem(i + 1));
    expect(() =>
      DailyListResponseSchema.parse({
        store_id: "FX-STR-01",
        date: "2026-09-30",
        available_dates: ["2026-09-30"],
        items: twenty,
        source: "fixtures",
        is_synthetic: true,
      }),
    ).not.toThrow();

    const twentyOne = Array.from({ length: 21 }, (_, i) => makeItem(i + 1));
    expect(() =>
      DailyListResponseSchema.parse({
        store_id: "FX-STR-01",
        date: "2026-09-30",
        available_dates: ["2026-09-30"],
        items: twentyOne,
        source: "fixtures",
        is_synthetic: true,
      }),
    ).toThrow();

    expect(() =>
      DailyListResponseSchema.parse({
        store_id: "FX-STR-01",
        date: "2026-09-30",
        available_dates: ["2026-09-30"],
        items: [{ ...makeItem(1), unknown_col: 123 }],
        source: "fixtures",
        is_synthetic: true,
      }),
    ).toThrow();
  });

  it("sorts daily items stably by rank ascending then sku_id ascending and caps at 20", () => {
    const items = [
      { ...BASE_ITEM, candidate_id: "c3", sku_id: "SKU-B", rank: 2 },
      { ...BASE_ITEM, candidate_id: "c2", sku_id: "SKU-A", rank: 2 },
      { ...BASE_ITEM, candidate_id: "c1", sku_id: "SKU-Z", rank: 1 },
    ];

    const sorted = sortDailyItemsStably(items);
    expect(sorted.map((x) => x.sku_id)).toEqual(["SKU-Z", "SKU-A", "SKU-B"]);
    expect(sorted.length).toBeLessThanOrEqual(MAX_DAILY_LIST_ROWS);
  });

  it("rejects unknown fields on CandidateDetail, SkuSeries, and Impact schemas", () => {
    expect(() =>
      CandidateDetailSchema.parse({
        candidate_id: "2026-09-30::FX-STR-01::FX-SKU-001",
        date: "2026-09-30",
        store_id: "FX-STR-01",
        sku_id: "FX-SKU-001",
        rank: 1,
        confidence: 0.9,
        reason: "0 sales",
        predicted_type: "phantom",
        is_hypothesis: false,
        sku_name: null,
        category: null,
        unit_price: 100,
        unit_margin: 25,
        onset_earliest: "2026-09-23",
        onset_most_likely: "2026-09-25",
        onset_latest: "2026-09-26",
        cause_hypotheses: [],
        evidence: {
          silent_days: 6,
          expected_daily_rate: 1.5,
          on_hand: 10,
          estimated_lost_units: 9,
          peer_store_sales_ratio: 0.8,
          peer_median_rate: 1.2,
          note: "synthetic",
          unexpected_field: 1,
        },
        source: "fixtures",
        is_synthetic: true,
      }),
    ).toThrow();

    expect(() =>
      SkuSeriesResponseSchema.parse({
        store_id: "FX-STR-01",
        sku_id: "FX-SKU-001",
        window_days: 28,
        points: [
          {
            date: "2026-09-30",
            units_sold: 0,
            expected_units: 1.5,
            on_hand: 6,
            on_promo: false,
            extra: "bad",
          },
        ],
        onset_window: null,
        silent_days: 6,
        series_source: "fixtures",
        fallback_notice: null,
      }),
    ).toThrow();

    expect(() =>
      ImpactResponseSchema.parse({
        dataset_name: "test",
        dataset_sha256: "abc",
        source: "fixtures",
        is_synthetic: true,
        tagged_inputs: [
          {
            name: "p20",
            label: "p20",
            value: 0.5,
            unit: "frac",
            tag: "DATA",
            source: "test",
          },
        ],
        dev_stores_summary: {
          scope_label: "13",
          n_stores: 13,
          uses_store_similarity_assumption: false,
          episodes_caught: 100,
          recovered_margin_inr: 1000,
          verification_cost_inr: 500,
          net_recovered_inr: 500,
          roi_multiple: 2,
          rogue_field: true,
        },
        chain_scaled_summary: {
          scope_label: "25",
          n_stores: 25,
          uses_store_similarity_assumption: true,
          episodes_caught: 200,
          recovered_margin_inr: 2000,
          verification_cost_inr: 1000,
          net_recovered_inr: 1000,
          roi_multiple: 2,
        },
        methodology_notes: ["note"],
      }),
    ).toThrow();
  });

  it("enforces StoreShelfResponseSchema allow-list and cap and prioritizes flagged SKUs under tier caps", () => {
    const validItem = (idx: number, flagged: boolean) => ({
      skuId: `FX-SKU-${String(idx).padStart(4, "0")}`,
      skuName: `Item ${idx}`,
      category: idx % 2 === 0 ? "Dairy" : "Beverages",
      shelfIndex: idx,
      state: flagged ? ("phantom" as const) : ("confirmed" as const),
      score: flagged ? 0.82 : null,
      rank: flagged ? idx + 1 : null,
      candidateId: flagged ? `2026-09-30::FX-STR-01::FX-SKU-${idx}` : null,
      fillerSource: flagged
        ? ("flagged" as const)
        : ("synthetic_filler" as const),
    });

    const base = {
      store_id: "FX-STR-01",
      date: "2026-09-30",
      source: "fixtures" as const,
      is_synthetic: true,
      filler_source: "synthetic_filler" as const,
      filler_notice: "Synthetic filler note",
      flagged_count: 1,
      total_count: 1,
      items: [validItem(0, true)],
    };

    expect(() => StoreShelfResponseSchema.parse(base)).not.toThrow();
    expect(() =>
      StoreShelfResponseSchema.parse({ ...base, rogue_meta: 1 }),
    ).toThrow();
    expect(() =>
      StoreShelfResponseSchema.parse({
        ...base,
        items: [{ ...validItem(0, true), hidden_cost: 99 }],
      }),
    ).toThrow();

    const tooMany = Array.from({ length: MAX_STORE_SHELF_ITEMS + 1 }, (_, i) =>
      validItem(i, false),
    );
    expect(() =>
      StoreShelfResponseSchema.parse({
        ...base,
        total_count: tooMany.length,
        items: tooMany,
      }),
    ).toThrow();

    // Filter + cap keeps flagged SKUs first even under tight low-tier cap
    const mixed = [
      validItem(0, false),
      validItem(1, false),
      { ...validItem(2, true), rank: 2, score: 0.7 },
      { ...validItem(3, true), rank: 1, score: 0.9 },
    ];
    const capped = filterAndCapStoreShelf(
      mixed,
      { type: "all", category: "all", minScore: 0, search: "" },
      2,
    );
    expect(capped.drawnItems.map((i) => i.rank)).toEqual([1, 2]);
    expect(capped.omittedCount).toBe(2);
    expect(capped.flaggedDrawnCount).toBe(2);

    const dairyOnly = filterAndCapStoreShelf(
      mixed,
      { type: "all", category: "Dairy", minScore: 0, search: "" },
      10,
    );
    expect(dairyOnly.matchedItems.every((i) => i.category === "Dairy")).toBe(
      true,
    );
  });
});
