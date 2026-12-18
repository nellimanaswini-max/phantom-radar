/**
 * Explicit allow-list Zod schemas for Phantom Radar frontend data layer.
 *
 * Field names are derived directly from:
 *  - submission/R1_predictions.csv (`date, store_id, sku_id, rank, confidence, reason, predicted_type`)
 *  - server/config/schema_map.yaml (`store_name, store_format, region, city_tier, label_split,
 *    sku_name, category, unit_price, unit_margin, units_sold, on_hand, on_promo`)
 *  - reports/impact.json
 *
 * Every object schema uses `.strict()` so unknown fields are rejected at runtime.
 */
import { z } from "zod";

export const MAX_DAILY_LIST_ROWS = 20 as const;
export const MAX_STORE_SHELF_ITEMS = 1200 as const;
export const STORE_SHELF_TARGET_SIZE = 800 as const;

export const ShelfStateSchema = z.enum([
  "confirmed",
  "phantom",
  "misplaced",
  "delisted",
  "suspected",
]);
export type ShelfState = z.infer<typeof ShelfStateSchema>;

export const ShelfFillerSourceSchema = z.enum([
  "catalogue",
  "synthetic_filler",
]);
export type ShelfFillerSource = z.infer<typeof ShelfFillerSourceSchema>;

export const IsoDateSchema = z
  .string()
  .regex(/^\d{4}-\d{2}-\d{2}$/, "Expected ISO YYYY-MM-DD date");

export const DataSourceKindSchema = z.enum(["fixtures", "local", "demo"]);
export type DataSourceKind = z.infer<typeof DataSourceKindSchema>;

export const PredictedTypeSchema = z.enum([
  "phantom",
  "misplaced",
  "delisted",
  "",
]);
export type PredictedType = z.infer<typeof PredictedTypeSchema>;

export const StoreFormatSchema = z.enum(["Hyper", "Market", "Express"]);
export type StoreFormat = z.infer<typeof StoreFormatSchema>;

export const CauseHypothesisSchema = z
  .object({
    cause: z.string().min(1).max(64),
    label: z.string().min(1).max(160),
    evidence: z.string().min(1).max(320),
    is_hypothesis: z.literal(true),
  })
  .strict();
export type CauseHypothesis = z.infer<typeof CauseHypothesisSchema>;

export const StoreSchema = z
  .object({
    store_id: z.string().min(1).max(64),
    store_name: z.string().min(1).max(160),
    store_format: StoreFormatSchema,
    region: z.string().min(1).max(64),
    city_tier: z.number().int().min(1).max(5).nullable(),
    label_split: z.enum(["dev_labelled", "test_hidden", "synthetic"]),
    available_dates: z.array(IsoDateSchema).min(1),
  })
  .strict();
export type StoreSummary = z.infer<typeof StoreSchema>;

export const StoresResponseSchema = z
  .object({
    source: DataSourceKindSchema,
    stores: z.array(StoreSchema).min(1),
  })
  .strict();
export type StoresResponse = z.infer<typeof StoresResponseSchema>;

export const DailyListItemSchema = z
  .object({
    candidate_id: z.string().min(1).max(160),
    date: IsoDateSchema,
    store_id: z.string().min(1).max(64),
    sku_id: z.string().min(1).max(64),
    rank: z.number().int().min(1).max(MAX_DAILY_LIST_ROWS),
    confidence: z.number().min(0).max(1),
    reason: z.string().min(1).max(320),
    predicted_type: PredictedTypeSchema,
    is_hypothesis: z.boolean(),
    sku_name: z.string().max(160).nullable(),
    category: z.string().max(80).nullable(),
    silent_days: z.number().int().min(0).nullable(),
    on_hand: z.number().min(0).nullable(),
    expected_daily_rate: z.number().min(0).nullable(),
    estimated_lost_units: z.number().min(0).nullable(),
    onset_earliest: IsoDateSchema.nullable(),
    onset_most_likely: IsoDateSchema.nullable(),
    onset_latest: IsoDateSchema.nullable(),
    cause_hypothesis: CauseHypothesisSchema.nullable(),
    source: DataSourceKindSchema,
  })
  .strict();
export type DailyListItem = z.infer<typeof DailyListItemSchema>;

export const DailyListResponseSchema = z
  .object({
    store_id: z.string().min(1).max(64),
    date: IsoDateSchema,
    available_dates: z.array(IsoDateSchema),
    items: z.array(DailyListItemSchema).max(MAX_DAILY_LIST_ROWS),
    source: DataSourceKindSchema,
    is_synthetic: z.boolean(),
  })
  .strict();
export type DailyListResponse = z.infer<typeof DailyListResponseSchema>;

export const CandidateEvidenceSchema = z
  .object({
    silent_days: z.number().int().min(0).nullable(),
    expected_daily_rate: z.number().min(0).nullable(),
    on_hand: z.number().min(0).nullable(),
    estimated_lost_units: z.number().min(0).nullable(),
    peer_store_sales_ratio: z.number().min(0).nullable(),
    peer_median_rate: z.number().min(0).nullable(),
    note: z.string().min(1).max(320),
  })
  .strict();
export type CandidateEvidence = z.infer<typeof CandidateEvidenceSchema>;

export const CandidateDetailSchema = z
  .object({
    candidate_id: z.string().min(1).max(160),
    date: IsoDateSchema,
    store_id: z.string().min(1).max(64),
    sku_id: z.string().min(1).max(64),
    rank: z.number().int().min(1).max(MAX_DAILY_LIST_ROWS),
    confidence: z.number().min(0).max(1),
    reason: z.string().min(1).max(320),
    predicted_type: PredictedTypeSchema,
    is_hypothesis: z.boolean(),
    sku_name: z.string().max(160).nullable(),
    category: z.string().max(80).nullable(),
    unit_price: z.number().min(0).nullable(),
    unit_margin: z.number().min(0).nullable(),
    onset_earliest: IsoDateSchema.nullable(),
    onset_most_likely: IsoDateSchema.nullable(),
    onset_latest: IsoDateSchema.nullable(),
    cause_hypotheses: z.array(CauseHypothesisSchema),
    evidence: CandidateEvidenceSchema,
    source: DataSourceKindSchema,
    is_synthetic: z.boolean(),
  })
  .strict();
export type CandidateDetail = z.infer<typeof CandidateDetailSchema>;

export const SkuSeriesPointSchema = z
  .object({
    date: IsoDateSchema,
    units_sold: z.number().min(0).nullable(),
    expected_units: z.number().min(0).nullable(),
    on_hand: z.number().nullable(),
    on_promo: z.boolean(),
  })
  .strict();
export type SkuSeriesPoint = z.infer<typeof SkuSeriesPointSchema>;

export const OnsetWindowSchema = z
  .object({
    earliest: IsoDateSchema,
    most_likely: IsoDateSchema,
    latest: IsoDateSchema,
  })
  .strict();

export const SkuSeriesResponseSchema = z
  .object({
    store_id: z.string().min(1).max(64),
    sku_id: z.string().min(1).max(64),
    window_days: z.number().int().min(1).max(180),
    points: z.array(SkuSeriesPointSchema),
    onset_window: OnsetWindowSchema.nullable(),
    silent_days: z.number().int().min(0).nullable(),
    series_source: z.enum([
      "fixtures",
      "local_raw",
      "fixtures_fallback",
      "demo",
    ]),
    fallback_notice: z.string().max(240).nullable(),
  })
  .strict();
export type SkuSeriesResponse = z.infer<typeof SkuSeriesResponseSchema>;

export const ImpactTaggedInputSchema = z
  .object({
    name: z.string().min(1),
    label: z.string().min(1),
    value: z.number(),
    unit: z.string().min(1),
    tag: z.enum(["DATA", "ASSUMPTION"]),
    source: z.string().min(1),
  })
  .strict();
export type ImpactTaggedInput = z.infer<typeof ImpactTaggedInputSchema>;

export const ImpactScopeSummarySchema = z
  .object({
    scope_label: z.string().min(1),
    n_stores: z.number().int().min(1),
    uses_store_similarity_assumption: z.boolean(),
    episodes_caught: z.number().min(0),
    recovered_margin_inr: z.number(),
    verification_cost_inr: z.number().min(0),
    net_recovered_inr: z.number(),
    roi_multiple: z.number(),
  })
  .strict();
export type ImpactScopeSummary = z.infer<typeof ImpactScopeSummarySchema>;

export const ImpactResponseSchema = z
  .object({
    dataset_name: z.string().min(1),
    dataset_sha256: z.string().min(1),
    source: DataSourceKindSchema,
    is_synthetic: z.boolean(),
    tagged_inputs: z.array(ImpactTaggedInputSchema).min(1),
    dev_stores_summary: ImpactScopeSummarySchema,
    chain_scaled_summary: ImpactScopeSummarySchema,
    methodology_notes: z.array(z.string().min(1)),
  })
  .strict();
export type ImpactResponse = z.infer<typeof ImpactResponseSchema>;

export const StoreShelfItemSchema = z
  .object({
    skuId: z.string().min(1).max(64),
    skuName: z.string().max(160).nullable(),
    category: z.string().min(1).max(80),
    shelfIndex: z.number().int().min(0),
    state: ShelfStateSchema,
    score: z.number().min(0).max(1).nullable(),
    rank: z.number().int().min(1).max(MAX_DAILY_LIST_ROWS).nullable(),
    candidateId: z.string().min(1).max(160).nullable(),
    fillerSource: z.enum(["flagged", "catalogue", "synthetic_filler"]),
  })
  .strict();
export type StoreShelfItem = z.infer<typeof StoreShelfItemSchema>;

export const StoreShelfResponseSchema = z
  .object({
    store_id: z.string().min(1).max(64),
    date: IsoDateSchema,
    source: DataSourceKindSchema,
    is_synthetic: z.boolean(),
    filler_source: ShelfFillerSourceSchema,
    filler_notice: z.string().min(1).max(240),
    flagged_count: z.number().int().min(0).max(MAX_DAILY_LIST_ROWS),
    total_count: z.number().int().min(1).max(MAX_STORE_SHELF_ITEMS),
    items: z.array(StoreShelfItemSchema).min(1).max(MAX_STORE_SHELF_ITEMS),
  })
  .strict();
export type StoreShelfResponse = z.infer<typeof StoreShelfResponseSchema>;

/** Deterministic comparator for daily candidate rows: rank asc, then sku_id asc. */
export function sortDailyItemsStably(
  items: readonly DailyListItem[],
): DailyListItem[] {
  return [...items]
    .sort((a, b) => {
      if (a.rank !== b.rank) return a.rank - b.rank;
      return a.sku_id.localeCompare(b.sku_id);
    })
    .slice(0, MAX_DAILY_LIST_ROWS);
}
