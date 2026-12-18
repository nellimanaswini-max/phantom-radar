/**
 * Pure filtering, prioritization, tier capping, and world-coordinate helpers
 * for the Store Twin (`/stores/[id]/twin`).
 */
import type {
  DailyListItem,
  ShelfState,
  StoreShelfItem,
} from "@/lib/data/schemas";
import type { ShelfBoxState, ShelfInstanceItem } from "@/three/ShelfInstances";

export type TwinTypeFilter = "all" | "flagged" | ShelfState;

export interface TwinFilterCriteria {
  readonly type: TwinTypeFilter;
  readonly category: string;
  readonly minScore: number;
  readonly search: string;
}

export interface CappedShelfResult {
  readonly matchedItems: readonly StoreShelfItem[];
  readonly drawnItems: readonly StoreShelfItem[];
  readonly omittedCount: number;
  readonly flaggedDrawnCount: number;
}

export function shelfStateToBoxState(state: ShelfState): ShelfBoxState {
  switch (state) {
    case "phantom":
      return 1;
    case "misplaced":
    case "suspected":
      return 2;
    case "delisted":
      return 3;
    default:
      return 0;
  }
}

export function matchesTwinFilter(
  item: StoreShelfItem,
  filter: TwinFilterCriteria,
): boolean {
  if (filter.type === "flagged" && item.rank === null) return false;
  if (
    filter.type !== "all" &&
    filter.type !== "flagged" &&
    item.state !== filter.type
  ) {
    return false;
  }
  if (filter.category !== "all" && item.category !== filter.category) {
    return false;
  }
  if (filter.minScore > 0) {
    if (item.score === null || item.score < filter.minScore) return false;
  }
  const needle = filter.search.trim().toLowerCase();
  if (needle.length > 0) {
    const inId = item.skuId.toLowerCase().includes(needle);
    const inName = (item.skuName ?? "").toLowerCase().includes(needle);
    const inCat = item.category.toLowerCase().includes(needle);
    if (!inId && !inName && !inCat) return false;
  }
  return true;
}

/**
 * Filter shelf SKUs and enforce the active quality tier's instance budget.
 * When `matchedItems.length > maxInstances`, flagged SKUs (`rank != null`,
 * ordered by rank asc) are kept first so no priority shelf risk is dropped.
 */
export function filterAndCapStoreShelf(
  allItems: readonly StoreShelfItem[],
  filter: TwinFilterCriteria,
  maxInstances: number,
): CappedShelfResult {
  const matched = allItems.filter((item) => matchesTwinFilter(item, filter));

  const prioritized = [...matched].sort((a, b) => {
    const aFlag = a.rank ?? 9999;
    const bFlag = b.rank ?? 9999;
    if (aFlag !== bFlag) return aFlag - bFlag;
    return a.shelfIndex - b.shelfIndex;
  });

  const cap = Math.max(0, maxInstances);
  const drawn = cap === 0 ? [] : prioritized.slice(0, cap);
  const omittedCount = Math.max(0, prioritized.length - drawn.length);
  const flaggedDrawnCount = drawn.filter((it) => it.rank !== null).length;

  return {
    matchedItems: prioritized,
    drawnItems: drawn,
    omittedCount,
    flaggedDrawnCount,
  };
}

export function buildTwinInstanceItems(
  items: readonly StoreShelfItem[],
): ShelfInstanceItem[] {
  return items.map((item, idx) => ({
    state: shelfStateToBoxState(item.state),
    score: item.score ?? 0,
    seed: ((item.shelfIndex * 43 + idx * 7 + 11) % 1000) / 1000,
    isTopFlagged: item.rank !== null,
  }));
}

/**
 * Computes exact world coordinates matching `ShelfInstances` aisle layout so
 * selecting a SKU in DOM or 3D smoothly flies the camera directly to that box.
 */
export function computeShelfBoxWorldPosition(
  instanceIndex: number,
  totalCount: number,
): [number, number, number] {
  const safeCount = Math.max(1, totalCount);
  const cols = Math.min(12, Math.max(4, Math.ceil(Math.sqrt(safeCount * 1.5))));
  const shelves = 4;

  const col = instanceIndex % cols;
  const shelf = Math.floor(instanceIndex / cols) % shelves;
  const aisleDepth = Math.floor(instanceIndex / (cols * shelves));

  const x = (col - (cols - 1) / 2) * 1.05;
  const y = (shelf - 1.5) * 1.15;
  const z = -aisleDepth * 1.35;
  return [x, y, z];
}

/** Maps a StoreShelfItem + optional matched Top-20 row into SkuDetailDrawer input. */
export function toDrawerDailyItem(
  shelfItem: StoreShelfItem,
  storeId: string,
  date: string,
  matchedDailyItem?: DailyListItem,
): DailyListItem {
  if (matchedDailyItem) return matchedDailyItem;

  const predictedType: DailyListItem["predicted_type"] =
    shelfItem.state === "phantom" ||
    shelfItem.state === "misplaced" ||
    shelfItem.state === "delisted"
      ? shelfItem.state
      : "";

  return {
    candidate_id:
      shelfItem.candidateId ?? `shelf::${storeId}::${shelfItem.skuId}`,
    date,
    store_id: storeId,
    sku_id: shelfItem.skuId,
    rank: shelfItem.rank ?? 20,
    confidence: shelfItem.score ?? 0,
    reason:
      shelfItem.state === "confirmed"
        ? "Confirmed in-stock SKU on the store shelf wall (healthy baseline, not flagged in Today's 20)."
        : `Suspected ${shelfItem.state} shelf item inspected from Store Twin.`,
    predicted_type: predictedType,
    is_hypothesis: shelfItem.state === "misplaced",
    sku_name: shelfItem.skuName,
    category: shelfItem.category,
    silent_days: shelfItem.state === "confirmed" ? 0 : null,
    on_hand: null,
    expected_daily_rate: null,
    estimated_lost_units: null,
    onset_earliest: null,
    onset_most_likely: null,
    onset_latest: null,
    cause_hypothesis: null,
    source: "fixtures",
  };
}
