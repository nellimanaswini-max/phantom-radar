"use client";

import * as Dialog from "@radix-ui/react-dialog";
import { useState } from "react";
import { Button } from "@/components/Button";
import { FixCard } from "@/components/retail/FixCard";
import { SalesVsStockChart } from "@/components/retail/SalesVsStockChart";
import { StampLabel } from "@/components/retail/StampLabel";
import { StickerBadge } from "@/components/retail/StickerBadge";
import { TapeStrip } from "@/components/retail/TapeStrip";
import { DataFallbackNotice } from "@/components/ui/DataFallbackNotice";
import { Icon } from "@/components/ui/Icon";
import { useCandidate, useSkuSeries } from "@/lib/data/hooks";
import type { DailyListItem } from "@/lib/data/schemas";
import {
  DEFAULT_LEAD_TIME_DAYS,
  type VerdictChoice,
  type VerdictRecord,
} from "@/lib/verdicts";

interface SkuDetailDrawerProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  storeId: string;
  item: DailyListItem | null;
  activeVerdict: VerdictRecord | null;
  onRecordVerdict: (verdict: VerdictChoice, leadTimeDays: number) => void;
}

export function SkuDetailDrawer({
  open,
  onOpenChange,
  storeId,
  item,
  activeVerdict,
  onRecordVerdict,
}: SkuDetailDrawerProps) {
  const [leadTimeDays, setLeadTimeDays] = useState<number>(
    DEFAULT_LEAD_TIME_DAYS,
  );
  const isShelfConfirmedOnly = Boolean(
    item && item.candidate_id.startsWith("shelf::"),
  );
  const {
    data: detail,
    isLoading: detailLoading,
    error: detailError,
  } = useCandidate(
    open && item && !isShelfConfirmedOnly ? item.candidate_id : undefined,
  );

  const {
    data: series,
    isLoading: seriesLoading,
    error: seriesError,
  } = useSkuSeries(
    open && item ? storeId : undefined,
    open && item ? item.sku_id : undefined,
    28,
  );

  const causeHypotheses =
    detail?.cause_hypotheses ??
    (item?.cause_hypothesis ? [item.cause_hypothesis] : []);

  return (
    <Dialog.Root open={open} onOpenChange={onOpenChange}>
      <Dialog.Portal>
        <Dialog.Overlay className="fixed inset-0 z-40 bg-[var(--pr-text-primary)]/40" />
        <Dialog.Content
          data-testid="sku-detail-drawer"
          className={[
            "fixed inset-y-0 right-0 z-50 flex w-full max-w-2xl flex-col",
            "border-l border-[var(--pr-surface-card-border)] bg-[var(--pr-surface-page)]",
            "shadow-[var(--pr-shadow-lg)] outline-none",
          ].join(" ")}
        >
          {/* Drawer Header */}
          <div className="flex items-start justify-between gap-3 border-b border-[var(--pr-surface-card-border)] bg-[var(--pr-surface-card)] px-5 py-4">
            <div className="min-w-0 space-y-1">
              <div className="flex flex-wrap items-center gap-2">
                <Dialog.Title className="font-mono text-lg font-bold text-[var(--pr-text-primary)]">
                  {item?.sku_id ?? "SKU Detail"}
                </Dialog.Title>
                {item && (
                  <StampLabel
                    type={item.predicted_type}
                    isHypothesis={item.is_hypothesis}
                  />
                )}
                <StickerBadge tone="paper">DEMO: NOT SAVED</StickerBadge>
              </div>
              <Dialog.Description className="text-xs text-[var(--pr-text-secondary)]">
                {item?.sku_name ?? "Flagged SKU evidence & 28-day trajectory"} ·
                Store <span className="font-mono">{storeId}</span> ·{" "}
                <span className="font-mono">{item?.date ?? ""}</span>
              </Dialog.Description>
            </div>

            <Dialog.Close asChild>
              <Button
                variant="secondary"
                size="sm"
                aria-label="Close SKU detail"
              >
                Close
              </Button>
            </Dialog.Close>
          </div>

          {/* Scrollable Body */}
          <div className="flex-1 space-y-5 overflow-y-auto px-5 py-5">
            {/* Fallback notice if series comes from fixtures_fallback */}
            {series?.fallback_notice && (
              <TapeStrip icon="info" label={series.fallback_notice}>
                <StickerBadge tone="amber">
                  SYNTHETIC FALLBACK SERIES
                </StickerBadge>
              </TapeStrip>
            )}

            {/* Reason Banner */}
            {item && (
              <div className="rounded-[var(--pr-radius-md)] border border-[var(--pr-surface-card-border)] bg-[var(--pr-surface-card)] p-4">
                <div className="font-mono text-[10px] font-semibold uppercase tracking-wider text-[var(--pr-text-muted)]">
                  Detection Reason
                </div>
                <p className="mt-1 text-sm font-medium text-[var(--pr-text-primary)]">
                  {item.reason}
                </p>
              </div>
            )}

            {/* ECharts Sales vs Stock Trajectory */}
            <section className="space-y-2 rounded-[var(--pr-radius-lg)] border border-[var(--pr-surface-card-border)] bg-[var(--pr-surface-card)] p-4">
              <div className="flex items-center justify-between gap-2">
                <h2 className="text-sm font-bold text-[var(--pr-text-primary)]">
                  Sales vs. System Stock (28 days)
                </h2>
                {series && (
                  <StickerBadge
                    tone={series.series_source === "local_raw" ? "ok" : "steel"}
                  >
                    {series.series_source}
                  </StickerBadge>
                )}
              </div>

              {seriesLoading && (
                <div className="h-72 animate-pulse rounded-[var(--pr-radius-md)] bg-[var(--pr-neutral-200)]" />
              )}
              {seriesError && (
                <DataFallbackNotice
                  title="Unable to load 28-day series"
                  message={
                    seriesError instanceof Error
                      ? seriesError.message
                      : "Unable to load series."
                  }
                />
              )}
              {series && <SalesVsStockChart series={series} />}
            </section>

            {/* Evidence Table & Peer-Store Comparison */}
            <section className="grid grid-cols-1 gap-4 sm:grid-cols-2">
              <div className="rounded-[var(--pr-radius-lg)] border border-[var(--pr-surface-card-border)] bg-[var(--pr-surface-card)] p-4">
                <h2 className="text-sm font-bold text-[var(--pr-text-primary)]">
                  Causal Evidence
                </h2>
                {detailLoading && (
                  <p className="mt-2 text-xs text-[var(--pr-text-muted)]">
                    Loading evidence…
                  </p>
                )}
                {detailError && (
                  <p className="mt-2 text-xs text-[var(--pr-signal-phantom-fg)]">
                    Could not load candidate detail.
                  </p>
                )}
                {isShelfConfirmedOnly && !detail && (
                  <p className="mt-2 text-xs text-[var(--pr-text-secondary)]">
                    Confirmed in-stock shelf item (no phantom candidate anomaly
                    flagged today).
                  </p>
                )}
                {detail && (
                  <dl className="mt-2.5 space-y-2 text-xs">
                    <div className="flex justify-between gap-2 border-b border-[var(--pr-surface-card-border)] pb-1">
                      <dt className="text-[var(--pr-text-muted)]">
                        Silent days
                      </dt>
                      <dd className="font-mono font-semibold">
                        {detail.evidence.silent_days ?? "Not available"}
                      </dd>
                    </div>
                    <div className="flex justify-between gap-2 border-b border-[var(--pr-surface-card-border)] pb-1">
                      <dt className="text-[var(--pr-text-muted)]">
                        System on-hand
                      </dt>
                      <dd className="font-mono font-semibold">
                        {detail.evidence.on_hand !== null
                          ? `${detail.evidence.on_hand} units`
                          : "Not available"}
                      </dd>
                    </div>
                    <div className="flex justify-between gap-2 border-b border-[var(--pr-surface-card-border)] pb-1">
                      <dt className="text-[var(--pr-text-muted)]">
                        Expected rate
                      </dt>
                      <dd className="font-mono font-semibold">
                        {detail.evidence.expected_daily_rate !== null
                          ? `${detail.evidence.expected_daily_rate.toFixed(2)}/d`
                          : "Not available"}
                      </dd>
                    </div>
                    <div className="flex justify-between gap-2 border-b border-[var(--pr-surface-card-border)] pb-1">
                      <dt className="text-[var(--pr-text-muted)]">
                        Est. units lost
                      </dt>
                      <dd className="font-mono font-semibold">
                        {detail.evidence.estimated_lost_units !== null
                          ? `~${detail.evidence.estimated_lost_units.toFixed(1)}`
                          : "Not available"}
                      </dd>
                    </div>
                    <div className="flex justify-between gap-2">
                      <dt className="text-[var(--pr-text-muted)]">
                        Onset window
                      </dt>
                      <dd className="font-mono font-semibold">
                        {detail.onset_most_likely
                          ? `${detail.onset_most_likely} (${detail.onset_earliest ?? "?"}..${detail.onset_latest ?? "?"})`
                          : "Not available"}
                      </dd>
                    </div>
                  </dl>
                )}
              </div>

              <div className="rounded-[var(--pr-radius-lg)] border border-[var(--pr-surface-card-border)] bg-[var(--pr-surface-card)] p-4">
                <h2 className="text-sm font-bold text-[var(--pr-text-primary)]">
                  Peer-Store &amp; Hypotheses
                </h2>
                <div className="mt-2.5 space-y-2.5 text-xs">
                  <div className="rounded-[var(--pr-radius-sm)] bg-[var(--pr-surface-card-muted)] p-2.5">
                    <div className="font-mono text-[10px] uppercase text-[var(--pr-text-muted)]">
                      Peer-Store Comparison
                    </div>
                    {detail?.evidence.peer_store_sales_ratio !== null &&
                    detail?.evidence.peer_store_sales_ratio !== undefined ? (
                      <p className="mt-1 font-mono text-[var(--pr-text-primary)]">
                        Peer ratio:{" "}
                        <strong>
                          {(
                            detail.evidence.peer_store_sales_ratio * 100
                          ).toFixed(0)}
                          %
                        </strong>{" "}
                        (peer median{" "}
                        {detail.evidence.peer_median_rate?.toFixed(2) ?? "—"}/d)
                      </p>
                    ) : (
                      <p className="mt-1 text-[var(--pr-text-secondary)]">
                        Peer-store comparison unavailable in this data source.
                      </p>
                    )}
                  </div>

                  <div>
                    <div className="font-mono text-[10px] uppercase text-[var(--pr-text-muted)]">
                      Cause Hypotheses
                    </div>
                    {causeHypotheses.length === 0 ? (
                      <p className="mt-1 text-[var(--pr-text-secondary)]">
                        Not available in this data source.
                      </p>
                    ) : (
                      <ul className="mt-1 space-y-1.5">
                        {causeHypotheses.map((h) => (
                          <li
                            key={h.cause}
                            className="rounded-[var(--pr-radius-sm)] border border-[var(--pr-surface-card-border)] p-2"
                          >
                            <div className="font-semibold text-[var(--pr-text-primary)]">
                              {h.label}{" "}
                              <span className="font-mono text-[10px] uppercase text-[var(--pr-text-muted)]">
                                (hypothesis)
                              </span>
                            </div>
                            <div className="mt-0.5 text-[var(--pr-text-secondary)]">
                              {h.evidence}
                            </div>
                          </li>
                        ))}
                      </ul>
                    )}
                  </div>
                </div>
              </div>
            </section>

            {/* Manager Verification Verdict (In-Memory Only) */}
            <section className="space-y-3 rounded-[var(--pr-radius-lg)] border border-[var(--pr-surface-card-border)] bg-[var(--pr-surface-card)] p-4">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <h2 className="text-sm font-bold text-[var(--pr-text-primary)]">
                    Shelf Verification Verdict
                  </h2>
                  <p className="text-xs text-[var(--pr-text-secondary)]">
                    Appends to in-memory log only (no browser storage, no
                    server).
                  </p>
                </div>
                <StickerBadge tone="amber">demo: not saved</StickerBadge>
              </div>

              <div className="flex items-center gap-2 text-xs">
                <label
                  htmlFor="lead-time-input"
                  className="font-mono text-[var(--pr-text-muted)]"
                >
                  Lead-time ASSUMPTION (days):
                </label>
                <input
                  id="lead-time-input"
                  type="number"
                  min={1}
                  max={30}
                  value={leadTimeDays}
                  onChange={(e) =>
                    setLeadTimeDays(
                      Math.max(1, Math.min(30, Number(e.target.value) || 3)),
                    )
                  }
                  className="w-16 rounded-[var(--pr-radius-sm)] border border-[var(--pr-surface-input-border)] bg-[var(--pr-surface-card)] px-2 py-1 font-mono text-xs text-[var(--pr-text-primary)]"
                />
              </div>

              <div className="flex flex-wrap gap-2">
                <Button
                  type="button"
                  variant="primary"
                  size="md"
                  onClick={() => onRecordVerdict("found_phantom", leadTimeDays)}
                >
                  <Icon name="check-circle" size={15} />
                  Confirmed Phantom
                </Button>
                <Button
                  type="button"
                  variant="secondary"
                  size="md"
                  onClick={() => onRecordVerdict("not_phantom", leadTimeDays)}
                >
                  <Icon name="package" size={15} />
                  Not a Phantom
                </Button>
                <Button
                  type="button"
                  variant="secondary"
                  size="md"
                  onClick={() => onRecordVerdict("unsure", leadTimeDays)}
                >
                  <Icon name="help-circle" size={15} />
                  Unsure
                </Button>
              </div>
            </section>

            {/* Fix Card appears when Confirmed Phantom */}
            {activeVerdict && activeVerdict.verdict === "found_phantom" && (
              <FixCard record={activeVerdict} />
            )}
          </div>
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}
