"use client";

import { useVirtualizer } from "@tanstack/react-virtual";
import Link from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useEffect, useMemo, useRef, useState } from "react";
import { Button } from "@/components/Button";
import { EmptyState } from "@/components/EmptyState";
import { useStoreShell } from "@/components/layout/StoreShellContext";
import { BarcodeDivider } from "@/components/retail/BarcodeDivider";
import { DailyListSkeleton } from "@/components/retail/DailyListSkeleton";
import { PriceTagRow } from "@/components/retail/PriceTagRow";
import { SkuDetailDrawer } from "@/components/retail/SkuDetailDrawer";
import { StampLabel } from "@/components/retail/StampLabel";
import { StickerBadge } from "@/components/retail/StickerBadge";
import { TapeStrip } from "@/components/retail/TapeStrip";
import { DataFallbackNotice } from "@/components/ui/DataFallbackNotice";
import { Icon } from "@/components/ui/Icon";
import { Select, type SelectOption } from "@/components/ui/Select";
import { useDailyList } from "@/lib/data/hooks";
import type { DailyListItem } from "@/lib/data/schemas";
import { buildDailyListCsv, downloadCsvFile } from "@/lib/exportCsv";
import {
  appendVerdictRecord,
  filterByConfidenceFloor,
  latestVerdictMap,
  type VerdictChoice,
  type VerdictRecord,
} from "@/lib/verdicts";

const CONFIDENCE_FLOOR_OPTIONS: readonly SelectOption[] = [
  { value: "0", label: "0% (All 20 slots)" },
  { value: "0.10", label: ">= 10% score floor" },
  { value: "0.25", label: ">= 25% score floor" },
  { value: "0.50", label: ">= 50% score floor" },
];

export function TodayWorkspace({ routeStoreId }: { routeStoreId: string }) {
  const router = useRouter();
  const pathname = usePathname();
  const searchParams = useSearchParams();
  const { source, stores, setSelectedStoreId } = useStoreShell();

  // Keep shell store context synchronized with URL store param
  useEffect(() => {
    if (routeStoreId && stores.some((s) => s.store_id === routeStoreId)) {
      setSelectedStoreId(routeStoreId);
    }
  }, [routeStoreId, stores, setSelectedStoreId]);

  const activeStore = useMemo(
    () => stores.find((s) => s.store_id === routeStoreId) ?? null,
    [stores, routeStoreId],
  );

  const [selectedDate, setSelectedDate] = useState<string | undefined>(
    undefined,
  );
  const [confidenceFloorStr, setConfidenceFloorStr] = useState<string>("0");
  // Strictly in-memory append-only verdict log (zero localStorage/sessionStorage/cookies)
  const [verdictLog, setVerdictLog] = useState<readonly VerdictRecord[]>([]);

  const { data, isLoading, error } = useDailyList(routeStoreId, selectedDate);

  const dateOptions: SelectOption[] = useMemo(() => {
    const dates = data?.available_dates ?? activeStore?.available_dates ?? [];
    return [...dates].reverse().map((d) => ({ value: d, label: d }));
  }, [data, activeStore]);

  const confidenceFloor = Number.parseFloat(confidenceFloorStr) || 0;
  const { visibleItems, emptySlotMessage } = useMemo(
    () => filterByConfidenceFloor(data?.items ?? [], confidenceFloor),
    [data, confidenceFloor],
  );

  const activeDate = data?.date ?? "";
  const verdictsBySku = useMemo(
    () => latestVerdictMap(verdictLog, routeStoreId, activeDate),
    [verdictLog, routeStoreId, activeDate],
  );

  // Query-parameter deep-link (`?sku=...`)
  const inspectedSkuParam = searchParams.get("sku");
  const inspectedItem: DailyListItem | null = useMemo(() => {
    if (!inspectedSkuParam || !data) return null;
    return data.items.find((item) => item.sku_id === inspectedSkuParam) ?? null;
  }, [inspectedSkuParam, data]);

  function openSkuDrawer(skuId: string) {
    const params = new URLSearchParams(searchParams.toString());
    params.set("sku", skuId);
    router.replace(`${pathname}?${params.toString()}`, { scroll: false });
  }

  function closeSkuDrawer() {
    const params = new URLSearchParams(searchParams.toString());
    params.delete("sku");
    const qs = params.toString();
    router.replace(qs ? `${pathname}?${qs}` : pathname, { scroll: false });
  }

  function handleRecordVerdict(verdict: VerdictChoice, leadTimeDays: number) {
    if (!inspectedItem || !activeDate) return;
    setVerdictLog((prev) =>
      appendVerdictRecord(prev, {
        storeId: routeStoreId,
        date: activeDate,
        skuId: inspectedItem.sku_id,
        verdict,
        previousOnHand: inspectedItem.on_hand,
        expectedDailyRate: inspectedItem.expected_daily_rate,
        leadTimeDays,
      }),
    );
  }

  // Virtualizer for Today's <= 20 rows
  const scrollParentRef = useRef<HTMLDivElement | null>(null);
  const rowVirtualizer = useVirtualizer({
    count: visibleItems.length,
    getScrollElement: () => scrollParentRef.current,
    estimateSize: () => 148,
    overscan: 5,
  });

  function handleExportCsv() {
    if (!data || visibleItems.length === 0) return;
    const csv = buildDailyListCsv(visibleItems);
    downloadCsvFile(`phantom-radar-${routeStoreId}-${data.date}.csv`, csv);
  }

  return (
    <div className="space-y-5">
      {/* Operational Header */}
      <section className="rounded-[var(--pr-radius-lg)] border border-[var(--pr-surface-card-border)] bg-[var(--pr-surface-card)] p-5 shadow-[var(--pr-shadow-sm)]">
        <div className="flex flex-col gap-4 lg:flex-row lg:items-start lg:justify-between">
          <div className="space-y-2">
            <div className="flex flex-wrap items-center gap-2">
              <StickerBadge tone="amber" icon="store">
                {activeStore?.store_format ?? "STORE"} ·{" "}
                {activeStore?.region ?? "REGION"}
              </StickerBadge>
              <StickerBadge tone="paper">
                {source === "demo"
                  ? "DEMO DATA: SYNTHETIC, OFFLINE"
                  : source === "local"
                    ? "LOCAL R1 CSV"
                    : "SYNTHETIC FIXTURES"}
              </StickerBadge>
              <StickerBadge tone="steel">demo: not saved</StickerBadge>
            </div>

            <h1 className="text-2xl font-bold tracking-tight text-[var(--pr-text-primary)] sm:text-3xl">
              Today&apos;s 20 Shelf Checks{" "}
              <span className="whitespace-nowrap font-mono text-xl text-[var(--pr-brand-primary)] sm:text-2xl">
                {routeStoreId}
              </span>
            </h1>
            <p className="max-w-2xl text-sm text-[var(--pr-text-secondary)]">
              Inspect any flagged SKU for its 28-day sales-versus-stock curve,
              onset estimate, and cause hypotheses. Verdicts are append-only in
              memory for this demo session.
            </p>
          </div>

          <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-3 lg:flex lg:items-end">
            <div className="flex flex-col gap-1 sm:min-w-[160px]">
              <label
                htmlFor="today-date-select"
                className="font-mono text-[10px] font-semibold uppercase tracking-wider text-[var(--pr-text-muted)]"
              >
                Dispatch Date
              </label>
              <Select
                id="today-date-select"
                ariaLabel="Today dispatch date"
                value={activeDate}
                onValueChange={(nextDate) => setSelectedDate(nextDate)}
                options={dateOptions}
                disabled={dateOptions.length === 0}
              />
            </div>

            <div className="flex flex-col gap-1 sm:min-w-[180px]">
              <label
                htmlFor="today-floor-select"
                className="font-mono text-[10px] font-semibold uppercase tracking-wider text-[var(--pr-text-muted)]"
              >
                Score Floor
              </label>
              <Select
                id="today-floor-select"
                ariaLabel="Confidence floor"
                value={confidenceFloorStr}
                onValueChange={setConfidenceFloorStr}
                options={CONFIDENCE_FLOOR_OPTIONS}
              />
            </div>

            <Button
              type="button"
              variant="secondary"
              size="md"
              onClick={handleExportCsv}
              disabled={visibleItems.length === 0}
            >
              <Icon name="clipboard-list" size={15} />
              <span>Export CSV</span>
            </Button>

            <Link
              href={`/stores/${encodeURIComponent(routeStoreId)}/twin`}
              className="inline-flex min-h-[44px] items-center justify-center gap-1.5 rounded-[var(--pr-radius-md)] border border-[var(--pr-brand-primary-border)] bg-[var(--pr-brand-primary-bg)] px-3.5 py-2 text-sm font-semibold text-[var(--pr-brand-primary-ink)] transition-colors hover:bg-[var(--pr-surface-tape)] hover:no-underline"
            >
              <Icon name="store" size={15} />
              <span>3D Store Twin</span>
            </Link>
          </div>
        </div>

        {emptySlotMessage && (
          <div className="mt-4">
            <TapeStrip icon="info" label={emptySlotMessage}>
              <span className="font-mono text-[11px]">
                Floor {(confidenceFloor * 100).toFixed(0)}%
              </span>
            </TapeStrip>
          </div>
        )}
      </section>

      <BarcodeDivider
        label="Ranked Candidate Queue (Virtualised)"
        code={
          data
            ? `${data.store_id} // ${data.date} · ${visibleItems.length}/20`
            : undefined
        }
      />

      {error && (
        <DataFallbackNotice
          title="Unable to load Today's 20 list"
          message={
            error instanceof Error
              ? error.message
              : "Failed to load today list."
          }
        />
      )}

      {isLoading && <DailyListSkeleton rows={6} />}

      {!isLoading && !error && visibleItems.length === 0 && (
        <EmptyState
          title="No items met the confidence floor"
          description={
            emptySlotMessage ??
            "Lower the score floor or pick another dispatch date."
          }
        />
      )}

      {!isLoading && !error && visibleItems.length > 0 && (
        <div
          ref={scrollParentRef}
          data-testid="today-virtual-list"
          className="max-h-[75vh] overflow-y-auto pr-1"
        >
          <div
            style={{
              height: `${rowVirtualizer.getTotalSize()}px`,
              width: "100%",
              position: "relative",
            }}
          >
            {rowVirtualizer.getVirtualItems().map((virtualRow) => {
              const item = visibleItems[virtualRow.index];
              const verdict = verdictsBySku.get(item.sku_id)?.verdict ?? null;

              return (
                <div
                  key={item.candidate_id}
                  data-index={virtualRow.index}
                  ref={rowVirtualizer.measureElement}
                  style={{
                    position: "absolute",
                    top: 0,
                    left: 0,
                    width: "100%",
                    transform: `translateY(${virtualRow.start}px)`,
                    paddingBottom: "10px",
                  }}
                >
                  <PriceTagRow
                    rank={item.rank}
                    skuId={item.sku_id}
                    skuName={item.sku_name}
                    category={item.category}
                    confidence={item.confidence}
                    predictedType={item.predicted_type}
                    isHypothesis={item.is_hypothesis}
                    reason={item.reason}
                    onHand={item.on_hand}
                    onsetEarliest={item.onset_earliest}
                    onsetMostLikely={item.onset_most_likely}
                    onsetLatest={item.onset_latest}
                    estimatedLostUnits={item.estimated_lost_units}
                    causeHypothesis={item.cause_hypothesis}
                    verdict={verdict}
                    onInspect={() => openSkuDrawer(item.sku_id)}
                  />
                </div>
              );
            })}
          </div>
        </div>
      )}

      {/* Append-only in-memory verdict log */}
      <section
        aria-label="In-memory verdict history"
        data-testid="verdict-history-log"
        className="rounded-[var(--pr-radius-lg)] border border-[var(--pr-surface-card-border)] bg-[var(--pr-surface-card)] p-4"
      >
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="text-sm font-bold text-[var(--pr-text-primary)]">
            Session Verdict Log (Append-Only · {verdictLog.length})
          </h2>
          <StickerBadge tone="paper">demo: not saved</StickerBadge>
        </div>

        {verdictLog.length === 0 ? (
          <p className="mt-2 text-xs text-[var(--pr-text-muted)]">
            No verdicts recorded yet in this session. Click &ldquo;Inspect
            SKU&rdquo; on any row above to verify a shelf and append an entry.
          </p>
        ) : (
          <ol className="mt-3 space-y-2 text-xs">
            {verdictLog.map((entry) => (
              <li
                key={entry.verdictId}
                className="flex flex-wrap items-center justify-between gap-2 rounded-[var(--pr-radius-sm)] border border-[var(--pr-surface-card-border)] bg-[var(--pr-surface-card-muted)] px-3 py-2 font-mono"
              >
                <div className="flex flex-wrap items-center gap-2">
                  <span className="font-bold">#{entry.seq}</span>
                  <span>{entry.skuId}</span>
                  <StampLabel
                    type={
                      entry.verdict === "found_phantom"
                        ? "phantom"
                        : entry.verdict === "not_phantom"
                          ? ""
                          : "misplaced"
                    }
                  />
                  <span>verdict={entry.verdict}</span>
                </div>
                <span className="text-[var(--pr-text-muted)]">
                  {entry.verdict === "found_phantom"
                    ? `stock ${entry.previousOnHand ?? "?"} -> 0 · reorder +${entry.reorder?.suggestedQty ?? 0}`
                    : "no stock adjustment"}
                </span>
              </li>
            ))}
          </ol>
        )}
      </section>

      {/* SKU Detail Drawer (Radix Dialog + ECharts + Fix Card) */}
      <SkuDetailDrawer
        open={Boolean(inspectedItem)}
        onOpenChange={(nextOpen) => {
          if (!nextOpen) closeSkuDrawer();
        }}
        storeId={routeStoreId}
        item={inspectedItem}
        activeVerdict={
          inspectedItem
            ? (verdictsBySku.get(inspectedItem.sku_id) ?? null)
            : null
        }
        onRecordVerdict={handleRecordVerdict}
      />
    </div>
  );
}
