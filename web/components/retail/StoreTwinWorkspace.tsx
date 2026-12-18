"use client";

import Link from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import {
  type KeyboardEvent,
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState,
} from "react";
import { Button } from "@/components/Button";
import { useStoreShell } from "@/components/layout/StoreShellContext";
import { BarcodeDivider } from "@/components/retail/BarcodeDivider";
import { SkuDetailDrawer } from "@/components/retail/SkuDetailDrawer";
import { StampLabel } from "@/components/retail/StampLabel";
import { StickerBadge } from "@/components/retail/StickerBadge";
import { TapeStrip } from "@/components/retail/TapeStrip";
import { Icon } from "@/components/ui/Icon";
import { Select, type SelectOption } from "@/components/ui/Select";
import { useDataSource } from "@/lib/data/DataSourceContext";
import { useDailyList, useStoreShelf } from "@/lib/data/hooks";
import type {
  DailyListItem,
  ShelfState,
  StoreShelfItem,
} from "@/lib/data/schemas";
import {
  buildTwinInstanceItems,
  computeShelfBoxWorldPosition,
  filterAndCapStoreShelf,
  toDrawerDailyItem,
  type TwinTypeFilter,
} from "@/lib/storeShelf";
import {
  publishTwinSceneInput,
  setTwinCameraFocus,
  subscribeTwinInteraction,
} from "@/lib/twinBridge";
import {
  appendVerdictRecord,
  type VerdictChoice,
  type VerdictRecord,
} from "@/lib/verdicts";
import { TIER_BUDGETS } from "@/three/quality";
import { useStageStatus } from "@/three/Stage";

const TYPE_FILTER_OPTIONS: readonly SelectOption[] = [
  { value: "all", label: "All Shelf SKUs" },
  { value: "flagged", label: "Top-20 Flagged Only" },
  { value: "phantom", label: "Phantom Only" },
  { value: "misplaced", label: "Misplaced (Hypothesis)" },
  { value: "delisted", label: "Delisted Decoys" },
  { value: "suspected", label: "Suspected (Unclassified)" },
  { value: "confirmed", label: "Confirmed In-Stock" },
];

const SCORE_FLOOR_OPTIONS: readonly SelectOption[] = [
  { value: "0", label: "All Scores" },
  { value: "0.25", label: "Score >= 25%" },
  { value: "0.5", label: "Score >= 50%" },
  { value: "0.75", label: "Score >= 75%" },
];

function stateToStampProps(state: ShelfState): {
  type: "phantom" | "misplaced" | "delisted" | "";
  isHypothesis: boolean;
} {
  if (state === "phantom") return { type: "phantom", isHypothesis: false };
  if (state === "misplaced") return { type: "misplaced", isHypothesis: true };
  if (state === "delisted") return { type: "delisted", isHypothesis: false };
  return { type: "", isHypothesis: false };
}

export function StoreTwinWorkspace({ routeStoreId }: { routeStoreId: string }) {
  const router = useRouter();
  const pathname = usePathname();
  const searchParams = useSearchParams();
  const { source, switchToDemo } = useDataSource();
  const { stores, setSelectedStoreId } = useStoreShell();
  const { tier, forceStaticFallback, invalidateStage } = useStageStatus();

  // Keep header store selector synced when routeStoreId exists in provider
  useEffect(() => {
    if (routeStoreId && stores.some((s) => s.store_id === routeStoreId)) {
      setSelectedStoreId(routeStoreId);
    }
  }, [routeStoreId, stores, setSelectedStoreId]);

  const {
    data: shelfData,
    isLoading: shelfLoading,
    error: shelfError,
  } = useStoreShelf(routeStoreId);
  const { data: dailyData } = useDailyList(
    shelfData ? routeStoreId : undefined,
  );

  // Filter states
  const [typeFilter, setTypeFilter] = useState<TwinTypeFilter>("all");
  const [categoryFilter, setCategoryFilter] = useState<string>("all");
  const [minScoreStr, setMinScoreStr] = useState<string>("0");
  const [searchQuery, setSearchQuery] = useState<string>("");

  // Interaction & roving keyboard state
  const [hoveredIdx, setHoveredIdx] = useState<number | null>(null);
  const [rovingIdx, setRovingIdx] = useState<number>(0);
  const [verdictLog, setVerdictLog] = useState<readonly VerdictRecord[]>([]);
  const optionRefs = useRef<Array<HTMLButtonElement | null>>([]);

  const categoryOptions: SelectOption[] = useMemo(() => {
    const unique = new Set<string>();
    for (const item of shelfData?.items ?? []) {
      unique.add(item.category);
    }
    return [
      { value: "all", label: "All Categories" },
      ...[...unique].sort().map((c) => ({ value: c, label: c })),
    ];
  }, [shelfData]);

  const maxInstances = TIER_BUDGETS[tier].maxInstances;
  const effectiveCap = forceStaticFallback ? 800 : maxInstances;
  const minScore = Number.parseFloat(minScoreStr) || 0;

  const { matchedItems, drawnItems, omittedCount, flaggedDrawnCount } =
    useMemo(() => {
      return filterAndCapStoreShelf(
        shelfData?.items ?? [],
        {
          type: typeFilter,
          category: categoryFilter,
          minScore,
          search: searchQuery,
        },
        effectiveCap,
      );
    }, [
      shelfData,
      typeFilter,
      categoryFilter,
      minScore,
      searchQuery,
      effectiveCap,
    ]);

  const instanceItems = useMemo(
    () => buildTwinInstanceItems(drawnItems),
    [drawnItems],
  );

  // Query-parameter deep link (`?sku=...`)
  const inspectedSkuParam = searchParams.get("sku");
  const selectedShelfIndex = useMemo(() => {
    if (!inspectedSkuParam) return null;
    const idx = drawnItems.findIndex((it) => it.skuId === inspectedSkuParam);
    return idx >= 0 ? idx : null;
  }, [drawnItems, inspectedSkuParam]);

  // Publish in-place updates to persistent 3D StoreTwin scene; clear on unmount or error
  useEffect(() => {
    if (shelfError || !shelfData || forceStaticFallback) {
      publishTwinSceneInput(null);
      return;
    }
    publishTwinSceneInput({
      storeId: routeStoreId,
      drawnItems,
      instanceItems,
      selectedIndex: selectedShelfIndex,
    });
    invalidateStage();
  }, [
    drawnItems,
    forceStaticFallback,
    instanceItems,
    invalidateStage,
    routeStoreId,
    selectedShelfIndex,
    shelfData,
    shelfError,
  ]);

  useEffect(() => {
    return () => {
      publishTwinSceneInput(null);
      setTwinCameraFocus(null);
    };
  }, []);

  const flyAndOpenSku = useCallback(
    (skuItem: StoreShelfItem, indexInDrawn: number) => {
      if (!forceStaticFallback && indexInDrawn >= 0 && drawnItems.length > 0) {
        const [x, y, z] = computeShelfBoxWorldPosition(
          indexInDrawn,
          drawnItems.length,
        );
        setTwinCameraFocus({
          position: [x, y + 0.65, z + 4.4],
          target: [x, y, z],
        });
        invalidateStage();
      }
      const params = new URLSearchParams(searchParams.toString());
      params.set("sku", skuItem.skuId);
      router.replace(`${pathname}?${params.toString()}`, { scroll: false });
    },
    [
      drawnItems.length,
      forceStaticFallback,
      invalidateStage,
      pathname,
      router,
      searchParams,
    ],
  );

  // Listen to 3D carton hover & click/tap events from ShelfInstances
  useEffect(() => {
    return subscribeTwinInteraction((ev) => {
      setHoveredIdx(ev.hoveredIndex);
      if (
        ev.selectedIndex !== null &&
        ev.selectedIndex >= 0 &&
        ev.selectedIndex < drawnItems.length
      ) {
        const clicked = drawnItems[ev.selectedIndex];
        setRovingIdx(ev.selectedIndex);
        flyAndOpenSku(clicked, ev.selectedIndex);
      }
    });
  }, [drawnItems, flyAndOpenSku]);

  const closeSkuDrawer = useCallback(() => {
    const params = new URLSearchParams(searchParams.toString());
    params.delete("sku");
    const qs = params.toString();
    router.replace(qs ? `${pathname}?${qs}` : pathname, { scroll: false });
  }, [pathname, router, searchParams]);

  const dailyBySkuMap = useMemo(() => {
    const map = new Map<string, DailyListItem>();
    for (const row of dailyData?.items ?? []) {
      map.set(row.sku_id, row);
    }
    return map;
  }, [dailyData]);

  const activeShelfItem: StoreShelfItem | null = useMemo(() => {
    if (inspectedSkuParam) {
      const fromMatched = matchedItems.find(
        (it) => it.skuId === inspectedSkuParam,
      );
      if (fromMatched) return fromMatched;
    }
    if (
      hoveredIdx !== null &&
      hoveredIdx >= 0 &&
      hoveredIdx < drawnItems.length
    ) {
      return drawnItems[hoveredIdx];
    }
    return matchedItems[0] ?? null;
  }, [drawnItems, hoveredIdx, inspectedSkuParam, matchedItems]);

  const inspectedDrawerItem: DailyListItem | null = useMemo(() => {
    if (!inspectedSkuParam || !shelfData) return null;
    const match = matchedItems.find((it) => it.skuId === inspectedSkuParam);
    if (!match) return null;
    return toDrawerDailyItem(
      match,
      routeStoreId,
      shelfData.date,
      dailyBySkuMap.get(match.skuId),
    );
  }, [dailyBySkuMap, inspectedSkuParam, matchedItems, routeStoreId, shelfData]);

  const activeVerdict: VerdictRecord | null = useMemo(() => {
    if (!inspectedDrawerItem) return null;
    for (let i = verdictLog.length - 1; i >= 0; i -= 1) {
      const rec = verdictLog[i];
      if (
        rec.storeId === routeStoreId &&
        rec.skuId === inspectedDrawerItem.sku_id
      ) {
        return rec;
      }
    }
    return null;
  }, [inspectedDrawerItem, routeStoreId, verdictLog]);

  function handleRecordVerdict(verdict: VerdictChoice, leadTimeDays: number) {
    if (!inspectedDrawerItem) return;
    setVerdictLog((prev) =>
      appendVerdictRecord(prev, {
        storeId: routeStoreId,
        date: inspectedDrawerItem.date,
        skuId: inspectedDrawerItem.sku_id,
        verdict,
        previousOnHand: inspectedDrawerItem.on_hand,
        expectedDailyRate: inspectedDrawerItem.expected_daily_rate,
        leadTimeDays,
      }),
    );
  }

  function handleListKeyDown(
    e: KeyboardEvent<HTMLButtonElement>,
    idx: number,
    item: StoreShelfItem,
  ) {
    const lastIdx = matchedItems.length - 1;
    if (lastIdx < 0) return;

    let nextIdx: number | null = null;
    if (e.key === "ArrowDown") {
      e.preventDefault();
      nextIdx = Math.min(lastIdx, idx + 1);
    } else if (e.key === "ArrowUp") {
      e.preventDefault();
      nextIdx = Math.max(0, idx - 1);
    } else if (e.key === "Home") {
      e.preventDefault();
      nextIdx = 0;
    } else if (e.key === "End") {
      e.preventDefault();
      nextIdx = lastIdx;
    } else if (e.key === "Enter" || e.key === " ") {
      e.preventDefault();
      setRovingIdx(idx);
      const drawnIdx = drawnItems.findIndex((d) => d.skuId === item.skuId);
      flyAndOpenSku(item, drawnIdx);
      return;
    }

    if (nextIdx !== null) {
      setRovingIdx(nextIdx);
      setHoveredIdx(nextIdx < drawnItems.length ? nextIdx : null);
      optionRefs.current[nextIdx]?.focus();
    }
  }

  if (shelfError) {
    const message =
      shelfError instanceof Error
        ? shelfError.message
        : `Unable to load shelf data for store "${routeStoreId}".`;
    return (
      <section
        role="alert"
        data-testid="twin-store-error"
        className="pointer-events-auto rounded-[var(--pr-radius-lg)] border border-[var(--pr-signal-phantom-border)] bg-[var(--pr-signal-phantom-bg)] p-6 text-[var(--pr-signal-phantom-fg)] shadow-[var(--pr-shadow-sm)]"
      >
        <div className="flex items-start gap-3">
          <Icon name="alert-triangle" size={20} className="mt-0.5 shrink-0" />
          <div className="space-y-3">
            <h1 className="text-xl font-bold">Store Twin Unavailable</h1>
            <p className="text-sm">{message}</p>
            <div className="flex flex-wrap items-center gap-2">
              {source === "local" && (
                <Button
                  type="button"
                  variant="primary"
                  size="md"
                  data-testid="switch-to-demo-button"
                  onClick={switchToDemo}
                >
                  <Icon name="package" size={16} />
                  <span>Switch to demo data</span>
                </Button>
              )}
              <Link
                href="/stores"
                className="inline-flex min-h-[44px] items-center gap-2 rounded-[var(--pr-radius-md)] border border-[var(--pr-surface-input-border)] bg-[var(--pr-surface-card)] px-4 py-2 text-sm font-semibold text-[var(--pr-text-primary)] hover:bg-[var(--pr-surface-card-muted)] hover:no-underline"
              >
                <Icon name="store" size={16} />
                <span>Return to Valid Store Preview</span>
              </Link>
            </div>
          </div>
        </div>
      </section>
    );
  }

  const activeStoreMeta =
    stores.find((s) => s.store_id === routeStoreId) ?? null;

  return (
    <div className="space-y-5">
      {/* Top Twin Command Header */}
      <section className="pointer-events-auto rounded-[var(--pr-radius-lg)] border border-[var(--pr-surface-card-border)] bg-[var(--pr-surface-card)] p-5 shadow-[var(--pr-shadow-sm)]">
        <div className="flex flex-col gap-4 lg:flex-row lg:items-start lg:justify-between">
          <div className="space-y-2">
            <div className="flex flex-wrap items-center gap-2">
              <StickerBadge tone="amber" icon="store">
                {activeStoreMeta?.store_format ?? "STORE"} ·{" "}
                {activeStoreMeta?.region ?? "REGION"}
              </StickerBadge>
              <span data-testid="twin-filler-label">
                <StickerBadge tone="paper">
                  {shelfData?.filler_source === "catalogue"
                    ? "FILLER: CATALOGUE"
                    : "FILLER: SYNTHETIC FILLER"}
                </StickerBadge>
              </span>
              <StickerBadge tone="steel">
                TIER: {tier.toUpperCase()} (
                {forceStaticFallback ? "2D PRIMARY" : "3D SHELF WALL"})
              </StickerBadge>
            </div>

            <h1 className="text-2xl font-bold tracking-tight text-[var(--pr-text-primary)] sm:text-3xl">
              Store Twin Command Wall{" "}
              <span className="whitespace-nowrap font-mono text-xl text-[var(--pr-brand-primary)] sm:text-2xl">
                {routeStoreId}
              </span>
            </h1>

            <p className="max-w-2xl text-sm text-[var(--pr-text-secondary)]">
              Solid clay cartons mark confirmed stock; dotted outlines mark
              suspected phantom, misplaced, or delisted items scaled by score.
              Hover/tap a carton or use the keyboard index below to fly the
              camera and open the SKU curve drawer.
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            {!forceStaticFallback && (
              <Button
                type="button"
                variant="secondary"
                size="md"
                onClick={() => {
                  setTwinCameraFocus(null);
                  invalidateStage();
                }}
              >
                <Icon name="refresh" size={15} />
                <span>Reset Camera</span>
              </Button>
            )}
            <Link
              href={`/stores/${encodeURIComponent(routeStoreId)}/today`}
              className="inline-flex min-h-[44px] items-center gap-2 rounded-[var(--pr-radius-md)] bg-[var(--pr-brand-primary)] px-4 py-2 text-sm font-semibold text-[var(--pr-text-inverse)] transition-colors hover:bg-[var(--pr-brand-primary-hover)] hover:no-underline"
            >
              <Icon name="clipboard-list" size={16} />
              <span>Open Today&apos;s 20</span>
            </Link>
          </div>
        </div>

        {/* Filter Controls */}
        <div className="mt-4 grid grid-cols-1 gap-3 border-t border-dashed border-[var(--pr-surface-card-border)] pt-4 sm:grid-cols-2 lg:grid-cols-4">
          <div className="flex flex-col gap-1">
            <label
              htmlFor="twin-type-filter"
              className="font-mono text-[10px] font-semibold uppercase tracking-wider text-[var(--pr-text-muted)]"
            >
              Shelf State / Type
            </label>
            <Select
              id="twin-type-filter"
              ariaLabel="Filter by shelf state"
              value={typeFilter}
              onValueChange={(v) => {
                setTypeFilter(v as TwinTypeFilter);
                setRovingIdx(0);
              }}
              options={TYPE_FILTER_OPTIONS}
            />
          </div>

          <div className="flex flex-col gap-1">
            <label
              htmlFor="twin-category-filter"
              className="font-mono text-[10px] font-semibold uppercase tracking-wider text-[var(--pr-text-muted)]"
            >
              Category
            </label>
            <Select
              id="twin-category-filter"
              ariaLabel="Filter by category"
              value={categoryFilter}
              onValueChange={(v) => {
                setCategoryFilter(v);
                setRovingIdx(0);
              }}
              options={categoryOptions}
            />
          </div>

          <div className="flex flex-col gap-1">
            <label
              htmlFor="twin-score-filter"
              className="font-mono text-[10px] font-semibold uppercase tracking-wider text-[var(--pr-text-muted)]"
            >
              Min Score
            </label>
            <Select
              id="twin-score-filter"
              ariaLabel="Filter by minimum score"
              value={minScoreStr}
              onValueChange={(v) => {
                setMinScoreStr(v);
                setRovingIdx(0);
              }}
              options={SCORE_FLOOR_OPTIONS}
            />
          </div>

          <div className="flex flex-col gap-1">
            <label
              htmlFor="twin-sku-search"
              className="font-mono text-[10px] font-semibold uppercase tracking-wider text-[var(--pr-text-muted)]"
            >
              Find SKU ID
            </label>
            <input
              id="twin-sku-search"
              type="search"
              value={searchQuery}
              onChange={(e) => {
                setSearchQuery(e.target.value);
                setRovingIdx(0);
              }}
              placeholder="e.g. FX-SKU-001"
              className="min-h-[44px] w-full rounded-[var(--pr-radius-md)] border border-[var(--pr-surface-input-border)] bg-[var(--pr-surface-card)] px-3 py-2 text-sm text-[var(--pr-text-primary)] placeholder:text-[var(--pr-text-muted)] focus-visible:outline-2 focus-visible:outline-[var(--pr-brand-primary)]"
            />
          </div>
        </div>

        {/* Explicit Filler & Tier Cap Notices */}
        {shelfData && (
          <div className="mt-4 space-y-2">
            <TapeStrip icon="info" label={shelfData.filler_notice}>
              <span
                data-testid="twin-cap-notice"
                className="font-mono text-[11px] font-semibold text-[var(--pr-text-primary)]"
              >
                {forceStaticFallback
                  ? `Static tier: ${matchedItems.length} of ${shelfData.total_count} SKUs in accessible list (0 WebGL instances drawn).`
                  : omittedCount > 0
                    ? `Drawing ${drawnItems.length} of ${matchedItems.length} matched SKUs (${flaggedDrawnCount} flagged prioritised; ${omittedCount} not drawn under ${tier.toUpperCase()} cap).`
                    : `Drawing ${drawnItems.length} of ${shelfData.total_count} shelf SKUs (${flaggedDrawnCount} flagged top-20 pulsing).`}
              </span>
            </TapeStrip>
          </div>
        )}
      </section>

      {/* Open window spacer on 3D tiers so the shelf wall sits clearly visible */}
      {!forceStaticFallback && (
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
          <div
            aria-hidden="true"
            className="pointer-events-none h-56 sm:h-72 lg:col-span-7"
          />

          {/* Live Hovered / Selected Carton Price-Tag Card */}
          <div className="pointer-events-auto lg:col-span-5 lg:self-end">
            {activeShelfItem && (
              <aside
                data-testid="twin-hover-card"
                aria-label="Focused shelf carton summary"
                className="rounded-[var(--pr-radius-lg)] border-2 border-dashed border-[var(--pr-brand-primary-border)] bg-[var(--pr-surface-card)] p-4 shadow-[var(--pr-shadow-md)]"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex items-center gap-2">
                    <Icon
                      name="tag"
                      size={15}
                      className="text-[var(--pr-brand-primary)]"
                    />
                    <span className="font-mono text-sm font-bold text-[var(--pr-text-primary)]">
                      {activeShelfItem.skuId}
                    </span>
                  </div>
                  <StampLabel {...stateToStampProps(activeShelfItem.state)} />
                </div>
                <p className="mt-1 text-xs font-medium text-[var(--pr-text-secondary)]">
                  {activeShelfItem.skuName ?? activeShelfItem.category}
                </p>
                <dl className="mt-2.5 grid grid-cols-3 gap-2 font-mono text-xs">
                  <div>
                    <dt className="text-[10px] uppercase text-[var(--pr-text-muted)]">
                      Shelf Bay #
                    </dt>
                    <dd className="font-semibold text-[var(--pr-text-primary)]">
                      #{activeShelfItem.shelfIndex + 1}
                    </dd>
                  </div>
                  <div>
                    <dt className="text-[10px] uppercase text-[var(--pr-text-muted)]">
                      Category
                    </dt>
                    <dd className="truncate font-semibold text-[var(--pr-text-primary)]">
                      {activeShelfItem.category}
                    </dd>
                  </div>
                  <div>
                    <dt className="text-[10px] uppercase text-[var(--pr-text-muted)]">
                      Score
                    </dt>
                    <dd className="font-semibold text-[var(--pr-text-primary)]">
                      {activeShelfItem.score !== null
                        ? `${Math.round(activeShelfItem.score * 100)}%`
                        : "Confirmed"}
                    </dd>
                  </div>
                </dl>
                <div className="mt-3">
                  <Button
                    type="button"
                    variant="primary"
                    size="sm"
                    onClick={() => {
                      const idx = drawnItems.findIndex(
                        (d) => d.skuId === activeShelfItem.skuId,
                      );
                      flyAndOpenSku(activeShelfItem, idx);
                    }}
                  >
                    Open SKU Curve Drawer
                  </Button>
                </div>
              </aside>
            )}
          </div>
        </div>
      )}

      <BarcodeDivider
        label={
          forceStaticFallback
            ? "Primary Store Shelf Index (Static Tier)"
            : "Accessible Shelf Keyboard Index"
        }
        code={`${matchedItems.length} MATCHED`}
      />

      {/* Accessible Keyboard List Alternative (roving tabindex + primary view in static tier) */}
      <section
        aria-label="Accessible store shelf SKU list"
        className="pointer-events-auto rounded-[var(--pr-radius-lg)] border border-[var(--pr-surface-card-border)] bg-[var(--pr-surface-card)] p-4 shadow-[var(--pr-shadow-sm)]"
      >
        <div className="mb-3 flex flex-wrap items-center justify-between gap-2 text-xs text-[var(--pr-text-muted)]">
          <span>
            Use <kbd className="rounded border px-1 font-mono">Up</kbd>/
            <kbd className="rounded border px-1 font-mono">Down</kbd> arrows and{" "}
            <kbd className="rounded border px-1 font-mono">Enter</kbd> to fly to
            any SKU and open its curve drawer.
          </span>
          <span className="font-mono font-semibold text-[var(--pr-text-primary)]">
            {matchedItems.length} SKUs listed
          </span>
        </div>

        {shelfLoading && (
          <p role="status" className="py-6 text-center text-sm">
            Loading store shelf twin…
          </p>
        )}

        {!shelfLoading && matchedItems.length === 0 && (
          <p role="status" className="py-6 text-center text-sm">
            No shelf SKUs match the active filters.
          </p>
        )}

        {!shelfLoading && matchedItems.length > 0 && (
          <div
            role="listbox"
            aria-label={`Shelf SKUs for ${routeStoreId}`}
            data-testid="twin-accessible-list"
            className="max-h-[440px] space-y-1.5 overflow-y-auto pr-1"
          >
            {matchedItems.map((item, idx) => {
              const isSelected = inspectedSkuParam === item.skuId;
              const isRoving =
                idx === Math.min(rovingIdx, matchedItems.length - 1);
              const stamp = stateToStampProps(item.state);
              return (
                <button
                  key={item.skuId}
                  ref={(el) => {
                    optionRefs.current[idx] = el;
                  }}
                  type="button"
                  role="option"
                  aria-selected={isSelected}
                  tabIndex={isRoving ? 0 : -1}
                  data-testid="twin-sku-option"
                  onKeyDown={(e) => handleListKeyDown(e, idx, item)}
                  onClick={() => {
                    setRovingIdx(idx);
                    const drawnIdx = drawnItems.findIndex(
                      (d) => d.skuId === item.skuId,
                    );
                    flyAndOpenSku(item, drawnIdx);
                  }}
                  className={[
                    "flex min-h-[52px] w-full flex-wrap items-center justify-between gap-2 rounded-[var(--pr-radius-md)] border px-3 py-2 text-left transition-colors focus-visible:outline-2 focus-visible:outline-[var(--pr-brand-primary)]",
                    isSelected
                      ? "border-[var(--pr-brand-primary)] bg-[var(--pr-surface-row-active)]"
                      : "border-[var(--pr-surface-card-border)] bg-[var(--pr-surface-page)] hover:bg-[var(--pr-surface-card-muted)]",
                  ].join(" ")}
                >
                  <div className="flex min-w-0 flex-wrap items-center gap-2.5">
                    <span className="font-mono text-xs text-[var(--pr-text-muted)]">
                      #{item.shelfIndex + 1}
                    </span>
                    <span className="font-mono text-sm font-bold text-[var(--pr-text-primary)]">
                      {item.skuId}
                    </span>
                    <span className="text-xs text-[var(--pr-text-secondary)]">
                      {item.skuName ?? item.category}
                    </span>
                    {item.rank !== null && (
                      <StickerBadge tone="amber">TOP #{item.rank}</StickerBadge>
                    )}
                  </div>

                  <div className="flex flex-wrap items-center gap-2.5 font-mono text-xs">
                    <span className="text-[var(--pr-text-muted)]">
                      {item.category}
                    </span>
                    {item.score !== null ? (
                      <span className="font-semibold text-[var(--pr-text-primary)]">
                        {Math.round(item.score * 100)}%
                      </span>
                    ) : (
                      <span className="text-[var(--pr-signal-ok-fg)]">
                        Confirmed stock
                      </span>
                    )}
                    {item.state === "confirmed" ? (
                      <StickerBadge tone="ok">CONFIRMED</StickerBadge>
                    ) : (
                      <StampLabel
                        type={stamp.type}
                        isHypothesis={stamp.isHypothesis}
                      />
                    )}
                  </div>
                </button>
              );
            })}
          </div>
        )}
      </section>

      {/* Prompt 19 SKU Detail Drawer (same query-param deep link `?sku=`) */}
      <SkuDetailDrawer
        open={Boolean(inspectedDrawerItem)}
        onOpenChange={(isOpen) => {
          if (!isOpen) closeSkuDrawer();
        }}
        storeId={routeStoreId}
        item={inspectedDrawerItem}
        activeVerdict={activeVerdict}
        onRecordVerdict={handleRecordVerdict}
      />
    </div>
  );
}
