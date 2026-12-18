"use client";

import { useMemo, useState } from "react";
import { Card, CardBody, CardHeader } from "@/components/Card";
import { ConfidenceBar } from "@/components/ConfidenceBar";
import { EmptyState } from "@/components/EmptyState";
import { useStoreShell } from "@/components/layout/StoreShellContext";
import { BarcodeDivider } from "@/components/retail/BarcodeDivider";
import { DailyListSkeleton } from "@/components/retail/DailyListSkeleton";
import { StampLabel } from "@/components/retail/StampLabel";
import { StickerBadge } from "@/components/retail/StickerBadge";
import { DataFallbackNotice } from "@/components/ui/DataFallbackNotice";
import { Select, type SelectOption } from "@/components/ui/Select";
import { useDailyList } from "@/lib/data/hooks";

export default function SkeletonPage() {
  const { source, selectedStoreId, selectedStore, storesLoading, storesError } =
    useStoreShell();

  const [chosenDateByStore, setChosenDateByStore] = useState<
    Record<string, string>
  >({});
  const requestedDate = selectedStoreId
    ? chosenDateByStore[selectedStoreId]
    : undefined;

  const {
    data,
    isLoading: listLoading,
    error: listError,
  } = useDailyList(selectedStoreId || undefined, requestedDate);

  const dateOptions: SelectOption[] = useMemo(() => {
    const dates = data?.available_dates ?? selectedStore?.available_dates ?? [];
    return [...dates].reverse().map((d) => ({ value: d, label: d }));
  }, [data, selectedStore]);

  const isLoading = storesLoading || listLoading;
  const listErrorMessage =
    listError instanceof Error ? listError.message : null;
  const errorMessage = storesError ?? listErrorMessage;

  return (
    <div className="space-y-5">
      <Card>
        <CardHeader
          title="Shelf Table Skeleton View"
          subtitle="Tabular daily-list view backed by the swappable DataProvider (no auth or backend required)."
          action={
            <StickerBadge tone={source === "fixtures" ? "steel" : "amber"}>
              {source === "demo"
                ? "DEMO OFFLINE"
                : source === "local"
                  ? "LOCAL CSV"
                  : "FIXTURES"}
            </StickerBadge>
          }
        />
        <CardBody className="flex flex-wrap items-end justify-between gap-4">
          <div className="space-y-1 text-sm text-[var(--pr-text-secondary)]">
            <div>
              Store:{" "}
              <strong className="font-mono text-[var(--pr-text-primary)]">
                {selectedStoreId || "—"}
              </strong>{" "}
              ({selectedStore?.store_name ?? "Loading…"})
            </div>
            <div>
              Rows:{" "}
              <strong className="font-mono text-[var(--pr-text-primary)]">
                {data?.items.length ?? 0}
              </strong>{" "}
              (max 20)
            </div>
          </div>

          <div className="flex flex-col gap-1 sm:w-52">
            <label
              htmlFor="skeleton-date-select"
              className="font-mono text-[10px] font-semibold uppercase tracking-wider text-[var(--pr-text-muted)]"
            >
              Date
            </label>
            <Select
              id="skeleton-date-select"
              ariaLabel="Skeleton table date"
              value={data?.date ?? ""}
              onValueChange={(nextDate) => {
                if (!selectedStoreId) return;
                setChosenDateByStore((prev) => ({
                  ...prev,
                  [selectedStoreId]: nextDate,
                }));
              }}
              options={dateOptions}
              disabled={dateOptions.length === 0}
            />
          </div>
        </CardBody>
      </Card>

      <BarcodeDivider
        label="Tabular Daily Candidate List"
        code={data ? `${data.store_id} // ${data.date}` : undefined}
      />

      {listErrorMessage && !storesError && (
        <DataFallbackNotice
          title="Unable to load shelf table"
          message={listErrorMessage}
        />
      )}

      {isLoading && <DailyListSkeleton rows={5} />}

      {!isLoading && !errorMessage && data && data.items.length === 0 && (
        <EmptyState />
      )}

      {!isLoading && !errorMessage && data && data.items.length > 0 && (
        <div className="overflow-x-auto rounded-[var(--pr-radius-lg)] border border-[var(--pr-surface-card-border)] bg-[var(--pr-surface-card)] shadow-[var(--pr-shadow-sm)]">
          <table className="w-full border-collapse text-left text-sm">
            <thead>
              <tr className="border-b border-[var(--pr-surface-card-border)] bg-[var(--pr-surface-card-muted)] font-mono text-xs uppercase tracking-wider text-[var(--pr-text-muted)]">
                <th className="px-4 py-3">Rank</th>
                <th className="px-4 py-3">SKU</th>
                <th className="px-4 py-3">Score</th>
                <th className="px-4 py-3">Type</th>
                <th className="px-4 py-3">Reason</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[var(--pr-surface-card-border)]">
              {data.items.map((item) => (
                <tr
                  key={item.candidate_id}
                  className="hover:bg-[var(--pr-surface-row-active)]"
                >
                  <td className="px-4 py-3 font-mono font-semibold tabular-nums text-[var(--pr-text-primary)]">
                    #{String(item.rank).padStart(2, "0")}
                  </td>
                  <td className="px-4 py-3 font-mono text-xs font-medium text-[var(--pr-text-primary)]">
                    {item.sku_id}
                  </td>
                  <td className="px-4 py-3">
                    <ConfidenceBar value={item.confidence} />
                  </td>
                  <td className="px-4 py-3">
                    <StampLabel
                      type={item.predicted_type}
                      isHypothesis={item.is_hypothesis}
                    />
                  </td>
                  <td className="px-4 py-3 text-[var(--pr-text-secondary)]">
                    {item.reason}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
