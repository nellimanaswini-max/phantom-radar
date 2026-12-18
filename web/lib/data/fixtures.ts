/**
 * Deterministic seeded synthetic fixtures provider (`NEXT_PUBLIC_DATA_SOURCE=fixtures`).
 *
 * Contains ZERO real or derived retail data:
 *  - 4 synthetic stores (Hyper, Market, Express across 4 regions)
 *  - 28 dates (2026-09-03 .. 2026-09-30)
 *  - 20 ranked items per store-day covering all predicted_type values
 *    (`phantom`, `misplaced`, `delisted`, `""`)
 */
import type { DataProvider } from "./provider";
import {
  type CandidateDetail,
  CandidateDetailSchema,
  type CauseHypothesis,
  type DailyListItem,
  type DailyListResponse,
  DailyListResponseSchema,
  type ImpactResponse,
  ImpactResponseSchema,
  MAX_DAILY_LIST_ROWS,
  type PredictedType,
  type ShelfState,
  type SkuSeriesPoint,
  type SkuSeriesResponse,
  SkuSeriesResponseSchema,
  sortDailyItemsStably,
  STORE_SHELF_TARGET_SIZE,
  type StoreShelfItem,
  type StoreShelfResponse,
  StoreShelfResponseSchema,
  type StoresResponse,
  StoresResponseSchema,
  type StoreSummary,
} from "./schemas";

const FIXTURE_SEED = 20260903;

const FIXTURE_DATES: readonly string[] = Array.from({ length: 28 }, (_, i) => {
  const day = String(i + 3).padStart(2, "0");
  return `2026-09-${day}`;
});

const FIXTURE_STORES: readonly Omit<StoreSummary, "available_dates">[] = [
  {
    store_id: "FX-STR-01",
    store_name: "Fixture Saffron Hyper 01",
    store_format: "Hyper",
    region: "South",
    city_tier: 1,
    label_split: "synthetic",
  },
  {
    store_id: "FX-STR-02",
    store_name: "Fixture Saffron Market 02",
    store_format: "Market",
    region: "West",
    city_tier: 2,
    label_split: "synthetic",
  },
  {
    store_id: "FX-STR-03",
    store_name: "Fixture Saffron Express 03",
    store_format: "Express",
    region: "North",
    city_tier: 1,
    label_split: "synthetic",
  },
  {
    store_id: "FX-STR-04",
    store_name: "Fixture Saffron Market 04",
    store_format: "Market",
    region: "East",
    city_tier: 2,
    label_split: "synthetic",
  },
];

interface FixtureSku {
  readonly sku_id: string;
  readonly sku_name: string;
  readonly category: string;
  readonly unit_price: number;
  readonly unit_margin: number;
}

const CATEGORIES = [
  "Dairy",
  "Beverages",
  "Snacks",
  "Staples",
  "Bakery",
  "Personal Care",
  "Household",
] as const;

const FIXTURE_SKUS: readonly FixtureSku[] = Array.from(
  { length: 36 },
  (_, i) => {
    const num = String(i + 1).padStart(3, "0");
    const category = CATEGORIES[i % CATEGORIES.length];
    return {
      sku_id: `FX-SKU-${num}`,
      sku_name: `Synthetic ${category} Item ${num}`,
      category,
      unit_price: Number((45 + ((i * 37) % 280)).toFixed(2)),
      unit_margin: Number((10 + ((i * 19) % 65)).toFixed(2)),
    };
  },
);

/** Deterministic Mulberry32 PRNG. */
function mulberry32(seed: number): () => number {
  let state = seed >>> 0;
  return () => {
    state = (state + 0x6d2b79f5) >>> 0;
    let t = Math.imul(state ^ (state >>> 15), 1 | state);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

function hashString(input: string): number {
  let h = FIXTURE_SEED;
  for (let i = 0; i < input.length; i += 1) {
    h = (Math.imul(31, h) + input.charCodeAt(i)) >>> 0;
  }
  return h;
}

function shiftIsoDate(isoDate: string, deltaDays: number): string {
  const d = new Date(`${isoDate}T00:00:00Z`);
  d.setUTCDate(d.getUTCDate() + deltaDays);
  return d.toISOString().slice(0, 10);
}

function buildCauseHypotheses(
  predictedType: PredictedType,
  silentDays: number,
  onHand: number,
  peerRatio: number,
): CauseHypothesis[] {
  if (predictedType === "phantom") {
    return [
      {
        cause: "record_frozen",
        label: "Frozen system stock vs physical empty shelf",
        evidence: `${onHand} units unchanged for ${silentDays}d while peer stores sell at ${(peerRatio * 100).toFixed(0)}% of norm.`,
        is_hypothesis: true,
      },
      {
        cause: "unexplained_loss_or_damage",
        label: "Unrecorded shrink or damaged backroom stock",
        evidence: `Zero POS scans over ${silentDays}d with positive on-hand balance.`,
        is_hypothesis: true,
      },
    ];
  }
  if (predictedType === "misplaced") {
    return [
      {
        cause: "transposition_or_misshelf",
        label: "Mis-shelved or facing-swapped with sibling SKU",
        evidence: `0 sales for ${silentDays}d while category sibling uplift exceeds +18%.`,
        is_hypothesis: true,
      },
      {
        cause: "receiving_or_putaway",
        label: "Putaway held in backroom staging",
        evidence: `${onHand} units received prior to silent stretch without shelf restock.`,
        is_hypothesis: true,
      },
    ];
  }
  if (predictedType === "delisted") {
    return [
      {
        cause: "range_delist_decoy",
        label: "Range delist / chain phase-out decoy",
        evidence: `${silentDays}d silence with peer store ratio ${peerRatio.toFixed(2)}x.`,
        is_hypothesis: true,
      },
    ];
  }
  return [];
}

function buildDailyRows(
  storeId: string,
  date: string,
): {
  items: DailyListItem[];
  details: Map<string, CandidateDetail>;
} {
  const rng = mulberry32(hashString(`${storeId}::${date}`));
  const storeOffset = FIXTURE_STORES.findIndex((s) => s.store_id === storeId);
  const safeStoreOffset = storeOffset >= 0 ? storeOffset : 0;

  const indices = FIXTURE_SKUS.map((_, idx) => idx);
  for (let i = indices.length - 1; i > 0; i -= 1) {
    const j = Math.floor(rng() * (i + 1));
    [indices[i], indices[j]] = [indices[j], indices[i]];
  }

  const typeSlots: PredictedType[] = [
    "phantom",
    "phantom",
    "phantom",
    "phantom",
    "phantom",
    "phantom",
    "phantom",
    "phantom",
    "phantom",
    "phantom",
    "misplaced",
    "misplaced",
    "misplaced",
    "misplaced",
    "misplaced",
    "",
    "",
    "",
    "delisted",
    "delisted",
  ];

  const items: DailyListItem[] = [];
  const details = new Map<string, CandidateDetail>();

  for (let idx = 0; idx < MAX_DAILY_LIST_ROWS; idx += 1) {
    const rank = idx + 1;
    const sku = FIXTURE_SKUS[indices[(idx + safeStoreOffset) % indices.length]];
    const predictedType = typeSlots[idx];
    const baseConf = Math.max(
      0.04,
      Math.min(0.95, 0.93 - idx * 0.043 - rng() * 0.02),
    );
    const confidence = Number(baseConf.toFixed(4));
    const silentDays =
      predictedType === "delisted"
        ? 18 + Math.floor(rng() * 14)
        : 3 + Math.floor(rng() * 15);
    const expectedRate = Number((0.45 + rng() * 3.2).toFixed(2));
    const onHand = 4 + Math.floor(rng() * 28);
    const lostUnits = Number((expectedRate * silentDays * 0.72).toFixed(1));
    const peerRatio = Number((0.35 + rng() * 0.9).toFixed(2));
    const peerMedianRate = Number((expectedRate * peerRatio).toFixed(2));

    const onsetMostLikely = shiftIsoDate(date, -silentDays);
    const onsetEarliest = shiftIsoDate(date, -(silentDays + 2));
    const onsetLatest = shiftIsoDate(date, -Math.max(1, silentDays - 1));
    const causeHypotheses = buildCauseHypotheses(
      predictedType,
      silentDays,
      onHand,
      peerRatio,
    );

    let reason: string;
    if (predictedType === "phantom") {
      reason = `0 sales for ${silentDays}d with ${onHand} frozen on hand (~${expectedRate}/d, ~${lostUnits} lost)`;
    } else if (predictedType === "misplaced") {
      reason = `Hypothesis (misplaced): 0 sales for ${silentDays}d, ${onHand} on hand; sibling +${Math.round(18 + rng() * 22)}%`;
    } else if (predictedType === "delisted") {
      reason = `Range-delist decoy candidate: ${silentDays}d flat stock (${onHand} units), peer demand low`;
    } else {
      reason = `Insufficient evidence: ${silentDays}d silent, ~${expectedRate}/d expected`;
    }

    const candidateId = `${date}::${storeId}::${sku.sku_id}`;
    const isHypothesis = predictedType === "misplaced";

    items.push({
      candidate_id: candidateId,
      date,
      store_id: storeId,
      sku_id: sku.sku_id,
      rank,
      confidence,
      reason,
      predicted_type: predictedType,
      is_hypothesis: isHypothesis,
      sku_name: sku.sku_name,
      category: sku.category,
      silent_days: silentDays,
      on_hand: onHand,
      expected_daily_rate: expectedRate,
      estimated_lost_units: lostUnits,
      onset_earliest: onsetEarliest,
      onset_most_likely: onsetMostLikely,
      onset_latest: onsetLatest,
      cause_hypothesis: causeHypotheses[0] ?? null,
      source: "fixtures",
    });

    details.set(candidateId, {
      candidate_id: candidateId,
      date,
      store_id: storeId,
      sku_id: sku.sku_id,
      rank,
      confidence,
      reason,
      predicted_type: predictedType,
      is_hypothesis: isHypothesis,
      sku_name: sku.sku_name,
      category: sku.category,
      unit_price: sku.unit_price,
      unit_margin: sku.unit_margin,
      onset_earliest: onsetEarliest,
      onset_most_likely: onsetMostLikely,
      onset_latest: onsetLatest,
      cause_hypotheses: causeHypotheses,
      evidence: {
        silent_days: silentDays,
        expected_daily_rate: expectedRate,
        on_hand: onHand,
        estimated_lost_units: lostUnits,
        peer_store_sales_ratio: peerRatio,
        peer_median_rate: peerMedianRate,
        note: "Deterministic synthetic fixture evidence (not real store data).",
      },
      source: "fixtures",
      is_synthetic: true,
    });
  }

  return { items: sortDailyItemsStably(items), details };
}

export class FixturesDataProvider implements DataProvider {
  readonly source = "fixtures" as const;

  async listStores(): Promise<StoresResponse> {
    return StoresResponseSchema.parse({
      source: "fixtures",
      stores: FIXTURE_STORES.map((s) => ({
        ...s,
        available_dates: [...FIXTURE_DATES],
      })),
    });
  }

  async dailyList(storeId: string, date?: string): Promise<DailyListResponse> {
    const storeExists = FIXTURE_STORES.some((s) => s.store_id === storeId);
    if (!storeExists) {
      throw new Error(`Unknown fixture store: ${storeId}`);
    }
    const targetDate =
      date && FIXTURE_DATES.includes(date)
        ? date
        : FIXTURE_DATES[FIXTURE_DATES.length - 1];
    const { items } = buildDailyRows(storeId, targetDate);

    return DailyListResponseSchema.parse({
      store_id: storeId,
      date: targetDate,
      available_dates: [...FIXTURE_DATES],
      items,
      source: "fixtures",
      is_synthetic: true,
    });
  }

  async candidate(id: string): Promise<CandidateDetail> {
    const parts = id.split("::");
    if (parts.length !== 3) {
      throw new Error(`Invalid candidate id format: ${id}`);
    }
    const [date, storeId] = parts;
    const { details } = buildDailyRows(storeId, date);
    const detail = details.get(id);
    if (!detail) {
      throw new Error(`Fixture candidate not found: ${id}`);
    }
    return CandidateDetailSchema.parse(detail);
  }

  async skuSeries(
    storeId: string,
    skuId: string,
    window = 28,
  ): Promise<SkuSeriesResponse> {
    const clampedWindow = Math.max(1, Math.min(180, window));
    const latestDate = FIXTURE_DATES[FIXTURE_DATES.length - 1];
    const { items } = buildDailyRows(storeId, latestDate);
    const matched = items.find((row) => row.sku_id === skuId);
    const silentTailDays = matched?.silent_days ?? 6;
    const expectedBase = matched?.expected_daily_rate ?? 1.8;

    const rng = mulberry32(hashString(`series::${storeId}::${skuId}`));
    const baseDate = new Date(`${latestDate}T00:00:00Z`);
    const points: SkuSeriesPoint[] = [];
    let stock = matched?.on_hand ?? 12 + Math.floor(rng() * 14);

    for (let i = clampedWindow - 1; i >= 0; i -= 1) {
      const d = new Date(baseDate.getTime() - i * 86_400_000);
      const iso = d.toISOString().slice(0, 10);
      const isSilentTail = i < silentTailDays;
      const onPromo = rng() < 0.16;
      const weekdayBoost = [0, 5, 6].includes(d.getUTCDay()) ? 1.2 : 0.92;
      const expectedUnits = Number(
        (expectedBase * weekdayBoost * (onPromo ? 1.25 : 1.0)).toFixed(2),
      );
      const unitsSold = isSilentTail
        ? 0
        : Math.max(0, Math.round(expectedUnits + (rng() - 0.45) * 1.5));
      if (!isSilentTail && rng() < 0.1) {
        stock += 10;
      }
      if (!isSilentTail) {
        stock = Math.max(matched?.on_hand ?? 4, stock - unitsSold);
      } else if (matched?.on_hand !== null && matched?.on_hand !== undefined) {
        stock = matched.on_hand;
      }
      points.push({
        date: iso,
        units_sold: unitsSold,
        expected_units: expectedUnits,
        on_hand: stock,
        on_promo: onPromo,
      });
    }

    const onsetMostLikely =
      matched?.onset_most_likely ?? shiftIsoDate(latestDate, -silentTailDays);
    const onsetEarliest =
      matched?.onset_earliest ??
      shiftIsoDate(latestDate, -(silentTailDays + 2));
    const onsetLatest =
      matched?.onset_latest ??
      shiftIsoDate(latestDate, -Math.max(1, silentTailDays - 1));

    return SkuSeriesResponseSchema.parse({
      store_id: storeId,
      sku_id: skuId,
      window_days: clampedWindow,
      points,
      onset_window: {
        earliest: onsetEarliest,
        most_likely: onsetMostLikely,
        latest: onsetLatest,
      },
      silent_days: silentTailDays,
      series_source: "fixtures",
      fallback_notice: null,
    });
  }

  async storeShelf(storeId: string): Promise<StoreShelfResponse> {
    if (!FIXTURE_STORES.some((s) => s.store_id === storeId)) {
      throw new Error(`Unknown store id "${storeId}" in fixtures provider.`);
    }

    const latestDate = FIXTURE_DATES[FIXTURE_DATES.length - 1];
    const daily = await this.dailyList(storeId, latestDate);
    const storeSeed = hashString(`shelf::${storeId}`);
    const rng = mulberry32(storeSeed);

    const items: StoreShelfItem[] = [];
    const usedIds = new Set<string>();

    // First insert the store's flagged Top-20 SKUs deterministically across bays
    daily.items.forEach((flagged, idx) => {
      usedIds.add(flagged.sku_id);
      const state: ShelfState =
        flagged.predicted_type === "" ? "suspected" : flagged.predicted_type;
      items.push({
        skuId: flagged.sku_id,
        skuName: flagged.sku_name,
        category: flagged.category ?? CATEGORIES[idx % CATEGORIES.length],
        shelfIndex: idx,
        state,
        score: flagged.confidence,
        rank: flagged.rank,
        candidateId: flagged.candidate_id,
        fillerSource: "flagged",
      });
    });

    // Pad deterministically up to STORE_SHELF_TARGET_SIZE (800) with confirmed synthetic SKUs
    let seq = 1;
    while (items.length < STORE_SHELF_TARGET_SIZE) {
      const skuId = `FX-SKU-${String(seq).padStart(4, "0")}`;
      seq += 1;
      if (usedIds.has(skuId)) continue;
      usedIds.add(skuId);

      const catIdx = Math.floor(rng() * CATEGORIES.length);
      const shelfIndex = items.length;
      items.push({
        skuId,
        skuName: `Synthetic ${CATEGORIES[catIdx]} SKU ${skuId.slice(-4)}`,
        category: CATEGORIES[catIdx],
        shelfIndex,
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
      source: "fixtures",
      is_synthetic: true,
      filler_source: "synthetic_filler",
      filler_notice:
        "Shelf wall populated with deterministic synthetic filler around the store's 20 flagged SKUs.",
      flagged_count: daily.items.length,
      total_count: items.length,
      items,
    });
  }

  async impact(): Promise<ImpactResponse> {
    return ImpactResponseSchema.parse({
      dataset_name: "Synthetic frontend fixtures (seeded demo)",
      dataset_sha256: "synthetic-fixtures-seed-20260903",
      source: "fixtures",
      is_synthetic: true,
      tagged_inputs: [
        {
          name: "precision_at_20",
          label: "Fixture precision@20",
          value: 0.48,
          unit: "fraction (0..1)",
          tag: "DATA",
          source: "Seeded synthetic fixture baseline",
        },
        {
          name: "minutes_per_check",
          label: "Associate time per shelf verification check",
          value: 1.5,
          unit: "minutes / check",
          tag: "ASSUMPTION",
          source: "Operational walk assumption",
        },
      ],
      dev_stores_summary: {
        scope_label: "3 synthetic fixture stores",
        n_stores: 3,
        uses_store_similarity_assumption: false,
        episodes_caught: 640,
        recovered_margin_inr: 185000,
        verification_cost_inr: 98550,
        net_recovered_inr: 86450,
        roi_multiple: 1.88,
      },
      chain_scaled_summary: {
        scope_label: "4 synthetic fixture stores",
        n_stores: 4,
        uses_store_similarity_assumption: true,
        episodes_caught: 853,
        recovered_margin_inr: 246667,
        verification_cost_inr: 131400,
        net_recovered_inr: 115267,
        roi_multiple: 1.88,
      },
      methodology_notes: [
        "All values in fixtures mode are deterministic synthetic data for UI development and CI.",
      ],
    });
  }
}

export const fixturesProvider = new FixturesDataProvider();
