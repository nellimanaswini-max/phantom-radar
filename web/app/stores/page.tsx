"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useMemo, useState } from "react";
import { EmptyState } from "@/components/EmptyState";
import { useStoreShell } from "@/components/layout/StoreShellContext";
import { BarcodeDivider } from "@/components/retail/BarcodeDivider";
import { DailyListSkeleton } from "@/components/retail/DailyListSkeleton";
import { PriceTagRow } from "@/components/retail/PriceTagRow";
import { StampLabel } from "@/components/retail/StampLabel";
import { StickerBadge } from "@/components/retail/StickerBadge";
import { DataFallbackNotice } from "@/components/ui/DataFallbackNotice";
import { Icon } from "@/components/ui/Icon";
import { Select, type SelectOption } from "@/components/ui/Select";
import { useDailyList, useSkuSeries } from "@/lib/data/hooks";
import type { PredictedType } from "@/lib/data/schemas";

export default function StoresPreviewPage() {
  const router = useRouter();
  const { source, selectedStoreId, selectedStore, storesLoading, storesError } =
    useStoreShell();

  const [chosenDateByStore, setChosenDateByStore] = useState<
    Record<string, string>
  >({});
  const requestedDate = selectedStoreId
    ? chosenDateByStore[selectedStoreId]
    : undefined;

  const {
    data: dailyData,
    isLoading: listLoading,
    error: listError,
  } = useDailyList(selectedStoreId || undefined, requestedDate);

  const firstSkuId = dailyData?.items[0]?.sku_id;
  const { data: leadSeries } = useSkuSeries(
    selectedStoreId || undefined,
    firstSkuId,
    28,
  );

  const dateOptions: SelectOption[] = useMemo(() => {
    const dates =
      dailyData?.available_dates ?? selectedStore?.available_dates ?? [];
    return [...dates].reverse().map((d) => ({
      value: d,
      label: d,
    }));
  }, [dailyData, selectedStore]);

  const typeCounts = useMemo(() => {
    const counts: Record<PredictedType, number> = {
      phantom: 0,
      misplaced: 0,
      delisted: 0,
      "": 0,
    };
    for (const item of dailyData?.items ?? []) {
      counts[item.predicted_type] += 1;
    }
    return counts;
  }, [dailyData]);

  const isLoading = storesLoading || listLoading;
  const listErrorMessage =
    listError instanceof Error ? listError.message : null;
  const errorMessage = storesError ?? listErrorMessage;

  const todayRouteHref = `/stores/${encodeURIComponent(
    selectedStoreId || "FX-STR-01",
  )}/today`;

  return (
    <div className="space-y-6">
      {/* Shelf Dispatch Slip Header */}
      <section className="rounded-[var(--pr-radius-lg)] border border-[var(--pr-surface-card-border)] bg-[var(--pr-surface-card)] p-5 shadow-[var(--pr-shadow-sm)]">
        <div className="flex flex-col gap-4 md:flex-row md:items-start md:justify-between">
          <div className="space-y-2">
            <div className="flex flex-wrap items-center gap-2">
              <StickerBadge tone="amber" icon="store">
                {selectedStore?.store_format ?? "STORE"} ·{" "}
                {selectedStore?.region ?? "REGION"}
              </StickerBadge>
              <StickerBadge tone="paper">
                {source === "demo"
                  ? "DEMO DATA: SYNTHETIC, OFFLINE"
                  : source === "local"
                    ? "R1 CSV PREVIEW (SYNTHETIC)"
                    : "SEEDED SYNTHETIC FIXTURES"}
              </StickerBadge>
            </div>

            <h1 className="text-2xl font-bold tracking-tight text-[var(--pr-text-primary)] sm:text-3xl">
              Today&apos;s Shelf Check{" "}
              <span className="whitespace-nowrap font-mono text-xl font-semibold text-[var(--pr-brand-primary)] sm:text-2xl">
                {selectedStoreId || "—"}
              </span>
            </h1>

            <p className="max-w-2xl text-sm text-[var(--pr-text-secondary)]">
              Pre-open priority list capped at 20 SKUs with positive system
              stock and zero recent sales. Open Today&apos;s 20 workspace to
              inspect 28-day SKU curves and log demo verification verdicts.
            </p>

            <div className="pt-1">
              <Link
                href={todayRouteHref}
                className="inline-flex min-h-[44px] items-center gap-2 rounded-[var(--pr-radius-md)] bg-[var(--pr-brand-primary)] px-4 py-2 text-sm font-semibold text-[var(--pr-text-inverse)] transition-colors hover:bg-[var(--pr-brand-primary-hover)] hover:no-underline"
              >
                <Icon name="clipboard-list" size={16} />
                <span>Open Today&apos;s 20 Workspace</span>
                <Icon name="chevron-right" size={16} />
              </Link>
            </div>
          </div>

          {/* Date Selector */}
          <div className="flex flex-col gap-1 sm:min-w-[190px]">
            <label
              htmlFor="preview-date-select"
              className="flex items-center gap-1.5 font-mono text-[10px] font-semibold uppercase tracking-wider text-[var(--pr-text-muted)]"
            >
              <Icon name="calendar" size={12} />
              <span>Dispatch Date</span>
            </label>
            <Select
              id="preview-date-select"
              ariaLabel="Dispatch date"
              value={dailyData?.date ?? ""}
              onValueChange={(nextDate) => {
                if (!selectedStoreId) return;
                setChosenDateByStore((prev) => ({
                  ...prev,
                  [selectedStoreId]: nextDate,
                }));
              }}
              options={dateOptions}
              disabled={dateOptions.length === 0}
              placeholder="Select date"
            />
          </div>
        </div>

        {/* Stamp Summary Strip */}
        <div className="mt-4 flex flex-wrap items-center justify-between gap-3 border-t border-dashed border-[var(--pr-surface-card-border)] pt-4">
          <div className="flex flex-wrap items-center gap-2.5">
            <div className="inline-flex items-center gap-1.5">
              <StampLabel type="phantom" />
              <span className="font-mono text-sm font-bold tabular-nums text-[var(--pr-text-primary)]">
                {typeCounts.phantom}
              </span>
            </div>
            <div className="inline-flex items-center gap-1.5">
              <StampLabel type="misplaced" />
              <span className="font-mono text-sm font-bold tabular-nums text-[var(--pr-text-primary)]">
                {typeCounts.misplaced}
              </span>
            </div>
            <div className="inline-flex items-center gap-1.5">
              <StampLabel type="delisted" />
              <span className="font-mono text-sm font-bold tabular-nums text-[var(--pr-text-primary)]">
                {typeCounts.delisted}
              </span>
            </div>
            <div className="inline-flex items-center gap-1.5">
              <StampLabel type="" />
              <span className="font-mono text-sm font-bold tabular-nums text-[var(--pr-text-primary)]">
                {typeCounts[""]}
              </span>
            </div>
          </div>

          <div className="font-mono text-xs text-[var(--pr-text-muted)]">
            Showing{" "}
            <strong className="text-[var(--pr-text-primary)]">
              {dailyData?.items.length ?? 0}
            </strong>{" "}
            / 20 slots · {selectedStore?.store_name ?? "Loading store…"}
          </div>
        </div>

        {/* Fallback notice when local mode runs without data/raw observations */}
        {leadSeries?.fallback_notice && (
          <div
            role="status"
            className="mt-3 flex items-start gap-2 rounded-[var(--pr-radius-md)] border border-[var(--pr-brand-primary-border)] bg-[var(--pr-brand-primary-bg)] px-3 py-2 text-xs text-[var(--pr-brand-primary-ink)]"
          >
            <Icon name="info" size={14} className="mt-0.5 shrink-0" />
            <span>{leadSeries.fallback_notice}</span>
          </div>
        )}
      </section>

      <BarcodeDivider
        label="Daily Shelf Queue Preview"
        code={
          dailyData
            ? `${dailyData.store_id} // ${dailyData.date}`
            : "INITIALISING"
        }
      />

      {listErrorMessage && !storesError && (
        <DataFallbackNotice
          title="Unable to load daily list"
          message={listErrorMessage}
        />
      )}

      {isLoading && <DailyListSkeleton rows={6} />}

      {!isLoading &&
        !errorMessage &&
        dailyData &&
        dailyData.items.length === 0 && <EmptyState />}

      {!isLoading &&
        !errorMessage &&
        dailyData &&
        dailyData.items.length > 0 && (
          <section
            aria-label="Today's top-20 shelf candidates"
            className="space-y-2.5"
          >
            {dailyData.items.map((item) => (
              <PriceTagRow
                key={item.candidate_id}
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
                onInspect={() =>
                  router.push(
                    `${todayRouteHref}?sku=${encodeURIComponent(item.sku_id)}`,
                  )
                }
              />
            ))}
          </section>
        )}
    </div>
  );
}
