/**
 * FixCard — displayed immediately when a manager logs a "Confirmed Phantom"
 * verdict in demo mode. Shows local before/after stock adjustment, a reorder
 * suggestion with an explicit ASSUMPTION-tagged lead time, and a recovery tracker.
 */
import { StickerBadge } from "@/components/retail/StickerBadge";
import { Icon } from "@/components/ui/Icon";
import type { VerdictRecord } from "@/lib/verdicts";

interface FixCardProps {
  record: VerdictRecord;
}

export function FixCard({ record }: FixCardProps) {
  if (record.verdict !== "found_phantom") {
    return null;
  }

  const prevStock =
    record.previousOnHand !== null
      ? `${record.previousOnHand} units`
      : "Unknown";
  const nextStock =
    record.adjustedOnHand !== null
      ? `${record.adjustedOnHand} units`
      : "0 units";

  return (
    <section
      data-testid="fix-card"
      aria-label={`Fix card for ${record.skuId}`}
      className="space-y-3 rounded-[var(--pr-radius-lg)] border border-[var(--pr-signal-ok-border)] bg-[var(--pr-signal-ok-bg)] p-4"
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <Icon
            name="check-circle"
            size={18}
            className="text-[var(--pr-signal-ok-fg)]"
          />
          <h3 className="text-sm font-bold text-[var(--pr-signal-ok-fg)]">
            Fix Card Applied ({record.skuId})
          </h3>
        </div>
        <StickerBadge tone="paper">DEMO: NOT SAVED</StickerBadge>
      </div>

      {/* 1. Local stock correction before -> after */}
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
        <div className="rounded-[var(--pr-radius-md)] border border-[var(--pr-surface-card-border)] bg-[var(--pr-surface-card)] p-3">
          <div className="font-mono text-[10px] font-semibold uppercase tracking-wider text-[var(--pr-text-muted)]">
            Local Stock Correction
          </div>
          <div className="mt-1 flex items-center gap-2 font-mono text-sm font-semibold text-[var(--pr-text-primary)]">
            <span>Before: {prevStock}</span>
            <Icon name="chevron-right" size={14} />
            <span className="text-[var(--pr-signal-ok-fg)]">
              After: {nextStock}
            </span>
          </div>
          <p className="mt-1 text-xs text-[var(--pr-text-secondary)]">
            Demo-only balance reset clears phantom stock lock in memory.
          </p>
        </div>

        {/* 2. Reorder suggestion with explicit ASSUMPTION label */}
        <div className="rounded-[var(--pr-radius-md)] border border-[var(--pr-surface-card-border)] bg-[var(--pr-surface-card)] p-3">
          <div className="flex items-center justify-between gap-2">
            <span className="font-mono text-[10px] font-semibold uppercase tracking-wider text-[var(--pr-text-muted)]">
              Reorder Suggestion
            </span>
            <StickerBadge tone="amber">ASSUMPTION</StickerBadge>
          </div>
          <div className="mt-1 font-mono text-sm font-bold text-[var(--pr-text-primary)]">
            +{record.reorder?.suggestedQty ?? 0} units (
            {record.reorder?.expectedDailyDemand ?? 0}/d ×{" "}
            {record.reorder?.leadTimeDays ?? 3}d lead time)
          </div>
          <p className="mt-1 text-xs text-[var(--pr-text-secondary)]">
            {record.reorder?.assumptionLabel}
          </p>
        </div>
      </div>

      {/* 3. Recovery tracker */}
      <div className="rounded-[var(--pr-radius-md)] border border-[var(--pr-surface-card-border)] bg-[var(--pr-surface-card)] p-3 text-xs">
        <div className="font-mono text-[10px] font-semibold uppercase tracking-wider text-[var(--pr-text-muted)]">
          Post-Fix Recovery Tracker
        </div>
        <p className="mt-1 text-[var(--pr-text-secondary)]">
          Pre-onset expected demand:{" "}
          <strong className="font-mono text-[var(--pr-text-primary)]">
            {record.expectedDailyRate !== null
              ? `${record.expectedDailyRate.toFixed(2)} units/day`
              : "Not available in this data source"}
          </strong>
          . Expected sales return is tracked once subsequent store-day receipts
          and POS scans arrive (gated until 5 confirmed fixes in production).
        </p>
      </div>
    </section>
  );
}
