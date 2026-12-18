/**
 * Pure synthetic hover/tap catalog & event bus for the 3D landing shelf.
 *
 * Strictly synthetic made-up SKUs (T3 constraint: never reads real data or
 * calls the `local` provider). Used on `/` when hovering (desktop) or tapping
 * (mobile / static tier) a shelf carton.
 */
import type { ShelfBoxState } from "@/three/ShelfInstances";

export interface SyntheticShelfTag {
  readonly index: number;
  readonly skuId: string;
  readonly skuName: string;
  readonly category: string;
  readonly bayLocation: string;
  readonly state: ShelfBoxState;
  readonly stateLabel: "PHANTOM" | "MISPLACED" | "DELISTED" | "HEALTHY";
  readonly systemOnHand: number;
  readonly recentZeroDays: number;
  readonly unitPriceInr: number;
  readonly note: string;
}

const CATALOG_TEMPLATES: ReadonlyArray<
  Omit<SyntheticShelfTag, "index" | "state" | "stateLabel">
> = [
  {
    skuId: "FX-SKU-0104",
    skuName: "Saffron Roast Coffee 250g",
    category: "Beverages · Bay A",
    bayLocation: "Aisle 02 · Shelf 03",
    systemOnHand: 6,
    recentZeroDays: 6,
    unitPriceInr: 285,
    note: "ERP shows +6 units on hand; POS scans stopped 6 days ago (SYNTHETIC EXAMPLE).",
  },
  {
    skuId: "FX-SKU-0117",
    skuName: "Cardamom Crisp Biscuits 200g",
    category: "Bakery · Bay B",
    bayLocation: "Aisle 04 · Shelf 02",
    systemOnHand: 11,
    recentZeroDays: 5,
    unitPriceInr: 140,
    note: "Fast-moving weekend SKU flatlined while ERP blocks replenishment (SYNTHETIC EXAMPLE).",
  },
  {
    skuId: "FX-SKU-0122",
    skuName: "Amber Wild Honey Jar 500g",
    category: "Pantry · Bay C",
    bayLocation: "Aisle 01 · Shelf 04",
    systemOnHand: 4,
    recentZeroDays: 8,
    unitPriceInr: 410,
    note: "Secondary end-cap placement hypothesis vs phantom shrinkage (SYNTHETIC EXAMPLE).",
  },
  {
    skuId: "FX-SKU-0139",
    skuName: "Pressed Mustard Oil 1L",
    category: "Staples · Bay D",
    bayLocation: "Aisle 06 · Shelf 01",
    systemOnHand: 9,
    recentZeroDays: 7,
    unitPriceInr: 230,
    note: "System stock positive without scan activity since promotion ended (SYNTHETIC EXAMPLE).",
  },
];

export function resolveSyntheticBoxTag(
  index: number,
  state: ShelfBoxState,
): SyntheticShelfTag {
  const safeIndex = Math.max(0, Math.floor(index));
  const tpl = CATALOG_TEMPLATES[safeIndex % CATALOG_TEMPLATES.length];
  const stateLabel: SyntheticShelfTag["stateLabel"] =
    state === 1
      ? "PHANTOM"
      : state === 2
        ? "MISPLACED"
        : state === 3
          ? "DELISTED"
          : "HEALTHY";

  return {
    ...tpl,
    index: safeIndex,
    skuId: `${tpl.skuId}-${String((safeIndex % 9) + 1)}`,
    state,
    stateLabel,
  };
}

type InspectListener = (tag: SyntheticShelfTag | null) => void;
const inspectListeners = new Set<InspectListener>();
let currentInspectTag: SyntheticShelfTag | null = null;

export function getSelectedSyntheticBox(): SyntheticShelfTag | null {
  return currentInspectTag;
}

export function publishSyntheticBoxSelection(
  tag: SyntheticShelfTag | null,
): void {
  currentInspectTag = tag;
  for (const fn of inspectListeners) {
    fn(tag);
  }
}

export function subscribeSyntheticBoxSelection(
  fn: InspectListener,
): () => void {
  inspectListeners.add(fn);
  return () => {
    inspectListeners.delete(fn);
  };
}
