/**
 * Bundled offline synthetic Demo DataProvider (`NEXT_PUBLIC_DATA_SOURCE=demo`).
 *
 * Serves a committed static JSON snapshot (`./demo-snapshot.json`) derived
 * strictly from the seeded synthetic fixtures. Makes zero runtime network
 * calls and uses zero browser storage (no IndexedDB, localStorage, or cookies).
 */
import { z } from "zod";
import rawSnapshot from "./demo-snapshot.json";
import { fixturesProvider } from "./fixtures";
import type { DataProvider } from "./provider";
import {
  type CandidateDetail,
  CandidateDetailSchema,
  CauseHypothesisSchema,
  type DailyListResponse,
  DailyListResponseSchema,
  DailyListItemSchema,
  type ImpactResponse,
  ImpactResponseSchema,
  IsoDateSchema,
  type SkuSeriesResponse,
  SkuSeriesResponseSchema,
  sortDailyItemsStably,
  STORE_SHELF_TARGET_SIZE,
  type StoreShelfItem,
  StoreShelfItemSchema,
  type StoreShelfResponse,
  StoreShelfResponseSchema,
  type StoresResponse,
  StoresResponseSchema,
} from "./schemas";

const DemoCandidateExtrasSchema = z
  .object({
    unit_price: z.number().min(0).nullable(),
    unit_margin: z.number().min(0).nullable(),
    cause_hypotheses: z.array(CauseHypothesisSchema),
    peer_store_sales_ratio: z.number().min(0).nullable(),
    peer_median_rate: z.number().min(0).nullable(),
  })
  .strict();

const DemoSnapshotSchema = z
  .object({
    source: z.literal("demo"),
    stores: StoresResponseSchema,
    dailyByStoreDate: z.record(
      z.string(),
      z.record(IsoDateSchema, z.array(DailyListItemSchema)),
    ),
    candidateExtrasById: z.record(z.string(), DemoCandidateExtrasSchema),
    seriesByStoreSku: z.record(z.string(), SkuSeriesResponseSchema),
    flaggedShelfByStore: z.record(z.string(), z.array(StoreShelfItemSchema)),
    impact: ImpactResponseSchema,
  })
  .strict();

type DemoSnapshot = z.infer<typeof DemoSnapshotSchema>;

const DEMO_CATEGORIES = [
  "Dairy",
  "Beverages",
  "Snacks",
  "Staples",
  "Bakery",
  "Personal Care",
  "Household",
] as const;

let cachedSnapshot: DemoSnapshot | null = null;

function getSnapshot(): DemoSnapshot {
  if (!cachedSnapshot) {
    cachedSnapshot = DemoSnapshotSchema.parse(rawSnapshot);
  }
  return cachedSnapshot;
}

export class DemoDataProvider implements DataProvider {
  readonly source = "demo" as const;

  async listStores(): Promise<StoresResponse> {
    return StoresResponseSchema.parse(getSnapshot().stores);
  }

  async dailyList(storeId: string, date?: string): Promise<DailyListResponse> {
    const snap = getSnapshot();
    const storeMeta = snap.stores.stores.find((s) => s.store_id === storeId);
    const byDate = snap.dailyByStoreDate[storeId];
    if (!storeMeta || !byDate) {
      throw new Error(`Unknown demo store: ${storeId}`);
    }
    const targetDate =
      date && storeMeta.available_dates.includes(date)
        ? date
        : storeMeta.available_dates[storeMeta.available_dates.length - 1];
    const items = sortDailyItemsStably(byDate[targetDate] ?? []);

    return DailyListResponseSchema.parse({
      store_id: storeId,
      date: targetDate,
      available_dates: [...storeMeta.available_dates],
      items,
      source: "demo",
      is_synthetic: true,
    });
  }

  async candidate(id: string): Promise<CandidateDetail> {
    const parts = id.split("::");
    if (parts.length !== 3) {
      throw new Error(`Invalid candidate id format: ${id}`);
    }
    const [date, storeId] = parts;
    const list = await this.dailyList(storeId, date);
    const item = list.items.find((row) => row.candidate_id === id);
    if (!item) {
      throw new Error(`Demo candidate not found: ${id}`);
    }
    const extras = getSnapshot().candidateExtrasById[id];

    return CandidateDetailSchema.parse({
      candidate_id: item.candidate_id,
      date: item.date,
      store_id: item.store_id,
      sku_id: item.sku_id,
      rank: item.rank,
      confidence: item.confidence,
      reason: item.reason,
      predicted_type: item.predicted_type,
      is_hypothesis: item.is_hypothesis,
      sku_name: item.sku_name,
      category: item.category,
      unit_price: extras?.unit_price ?? null,
      unit_margin: extras?.unit_margin ?? null,
      onset_earliest: item.onset_earliest,
      onset_most_likely: item.onset_most_likely,
      onset_latest: item.onset_latest,
      cause_hypotheses:
        extras?.cause_hypotheses ??
        (item.cause_hypothesis ? [item.cause_hypothesis] : []),
      evidence: {
        silent_days: item.silent_days,
        expected_daily_rate: item.expected_daily_rate,
        on_hand: item.on_hand,
        estimated_lost_units: item.estimated_lost_units,
        peer_store_sales_ratio: extras?.peer_store_sales_ratio ?? null,
        peer_median_rate: extras?.peer_median_rate ?? null,
        note: "Demo data: synthetic, offline — bundled static snapshot (zero network).",
      },
      source: "demo",
      is_synthetic: true,
    });
  }

  async skuSeries(
    storeId: string,
    skuId: string,
    window = 28,
  ): Promise<SkuSeriesResponse> {
    const clampedWindow = Math.max(1, Math.min(180, window));
    const snap = getSnapshot();
    const bundled = snap.seriesByStoreSku[`${storeId}::${skuId}`];
    if (bundled) {
      return SkuSeriesResponseSchema.parse({
        ...bundled,
        window_days: clampedWindow,
        points: bundled.points.slice(-clampedWindow),
        series_source: "demo",
      });
    }

    const fallback = await fixturesProvider.skuSeries(
      storeId,
      skuId,
      clampedWindow,
    );
    return SkuSeriesResponseSchema.parse({
      ...fallback,
      series_source: "demo",
      fallback_notice: null,
    });
  }

  async storeShelf(storeId: string): Promise<StoreShelfResponse> {
    const snap = getSnapshot();
    const storeMeta = snap.stores.stores.find((s) => s.store_id === storeId);
    const flagged = snap.flaggedShelfByStore[storeId];
    if (!storeMeta || !flagged) {
      throw new Error(`Unknown store id "${storeId}" in demo provider.`);
    }

    const latestDate =
      storeMeta.available_dates[storeMeta.available_dates.length - 1];
    const items: StoreShelfItem[] = flagged.map((it) => ({ ...it }));
    const usedIds = new Set(items.map((it) => it.skuId));

    let seq = 1;
    while (items.length < STORE_SHELF_TARGET_SIZE) {
      const skuId = `FX-SKU-${String(seq).padStart(4, "0")}`;
      seq += 1;
      if (usedIds.has(skuId)) continue;
      usedIds.add(skuId);
      const category = DEMO_CATEGORIES[items.length % DEMO_CATEGORIES.length];
      items.push({
        skuId,
        skuName: `Synthetic ${category} SKU ${skuId.slice(-4)}`,
        category,
        shelfIndex: items.length,
        state: "confirmed",
        score: null,
        rank: null,
        candidateId: null,
        fillerSource: "synthetic_filler",
      });
    }

    return StoreShelfResponseSchema.parse({
      store_id: storeId,
      date: latestDate,
      source: "demo",
      is_synthetic: true,
      filler_source: "synthetic_filler",
      filler_notice:
        "Demo data: synthetic, offline — bundled 20 flagged SKUs + deterministic synthetic filler.",
      flagged_count: flagged.length,
      total_count: items.length,
      items,
    });
  }

  async impact(): Promise<ImpactResponse> {
    return ImpactResponseSchema.parse(getSnapshot().impact);
  }
}

export const demoProvider = new DemoDataProvider();
