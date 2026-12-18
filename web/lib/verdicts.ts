/**
 * Client-side in-memory-only verdict state and Fix Card arithmetic.
 *
 * Strictly NO localStorage, NO sessionStorage, NO cookies (RULES §I61 / Prompt 19 T3).
 * All records are append-only in memory and clearly labelled "demo: not saved".
 */
import { MAX_DAILY_LIST_ROWS, type DailyListItem } from "@/lib/data/schemas";

export type VerdictChoice = "found_phantom" | "not_phantom" | "unsure";

export const DEFAULT_LEAD_TIME_DAYS = 3 as const;

export interface ReorderSuggestion {
  readonly expectedDailyDemand: number;
  readonly leadTimeDays: number;
  readonly suggestedQty: number;
  readonly assumptionLabel: string;
}

export interface VerdictRecord {
  readonly verdictId: string;
  readonly seq: number;
  readonly recordedAtIso: string;
  readonly storeId: string;
  readonly date: string;
  readonly skuId: string;
  readonly verdict: VerdictChoice;
  readonly previousOnHand: number | null;
  readonly adjustedOnHand: number | null;
  readonly reorder: ReorderSuggestion | null;
  readonly expectedDailyRate: number | null;
}

export function computeDemoReorder(
  expectedDailyRate: number | null,
  leadTimeDays: number = DEFAULT_LEAD_TIME_DAYS,
): ReorderSuggestion {
  const safeLead = Math.max(1, Math.min(30, Math.round(leadTimeDays)));
  const safeRate =
    expectedDailyRate !== null && Number.isFinite(expectedDailyRate)
      ? Math.max(0, expectedDailyRate)
      : 1.0;
  const suggestedQty = Math.max(1, Math.ceil(safeRate * safeLead));

  return {
    expectedDailyDemand: Number(safeRate.toFixed(2)),
    leadTimeDays: safeLead,
    suggestedQty,
    assumptionLabel: `ASSUMPTION: ${safeLead}-day replenishment lead time (editable demo assumption, not measured from ERP).`,
  };
}

export function appendVerdictRecord(
  log: readonly VerdictRecord[],
  input: {
    storeId: string;
    date: string;
    skuId: string;
    verdict: VerdictChoice;
    previousOnHand: number | null;
    expectedDailyRate: number | null;
    leadTimeDays?: number;
  },
): readonly VerdictRecord[] {
  const seq = log.length + 1;
  const isConfirmedPhantom = input.verdict === "found_phantom";
  const adjustedOnHand = isConfirmedPhantom ? 0 : input.previousOnHand;
  const reorder = isConfirmedPhantom
    ? computeDemoReorder(
        input.expectedDailyRate,
        input.leadTimeDays ?? DEFAULT_LEAD_TIME_DAYS,
      )
    : null;

  const entry: VerdictRecord = {
    verdictId: `demo-verdict-${seq}`,
    seq,
    recordedAtIso: new Date().toISOString(),
    storeId: input.storeId,
    date: input.date,
    skuId: input.skuId,
    verdict: input.verdict,
    previousOnHand: input.previousOnHand,
    adjustedOnHand,
    reorder,
    expectedDailyRate: input.expectedDailyRate,
  };

  return [...log, entry];
}

export function latestVerdictMap(
  log: readonly VerdictRecord[],
  storeId: string,
  date: string,
): Map<string, VerdictRecord> {
  const map = new Map<string, VerdictRecord>();
  for (const entry of log) {
    if (entry.storeId === storeId && entry.date === date) {
      map.set(entry.skuId, entry);
    }
  }
  return map;
}

export interface ConfidenceFloorFilterResult {
  readonly visibleItems: readonly DailyListItem[];
  readonly emptySlots: number;
  readonly emptySlotMessage: string | null;
}

export function filterByConfidenceFloor(
  items: readonly DailyListItem[],
  confidenceFloor: number,
): ConfidenceFloorFilterResult {
  const clampedFloor = Math.max(0, Math.min(1, confidenceFloor));
  const visibleItems = items
    .filter((item) => item.confidence >= clampedFloor)
    .slice(0, MAX_DAILY_LIST_ROWS);
  const emptySlots = Math.max(0, MAX_DAILY_LIST_ROWS - visibleItems.length);

  const emptySlotMessage =
    visibleItems.length < MAX_DAILY_LIST_ROWS
      ? `Only ${visibleItems.length} item${visibleItems.length === 1 ? "" : "s"} met the confidence floor today (${emptySlots} slot${emptySlots === 1 ? "" : "s"} left empty).`
      : null;

  return {
    visibleItems,
    emptySlots,
    emptySlotMessage,
  };
}
