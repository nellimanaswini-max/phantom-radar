/**
 * PriceTagRow — shelf-edge price-tag list row for Today's top-20 candidates.
 *
 * Shows rank, SKU, score (never called a probability without calibration),
 * type stamp, one-line reason, system stock, onset estimate, units lost since
 * onset, cause hypothesis (explicitly labelled "hypothesis"), and optional
 * in-memory demo verdict status.
 */
import { ConfidenceBar } from "@/components/ConfidenceBar";
import { StampLabel } from "@/components/retail/StampLabel";
import { StickerBadge } from "@/components/retail/StickerBadge";
import { Icon } from "@/components/ui/Icon";
import { InfoTooltip } from "@/components/ui/Tooltip";
import type { CauseHypothesis } from "@/lib/data/schemas";
import { type CandidateType, typeBadgeClasses } from "@/lib/tokens";
import type { VerdictChoice } from "@/lib/verdicts";

export interface PriceTagRowProps {
  rank: number;
  skuId: string;
  skuName?: string | null;
  category?: string | null;
  confidence: number;
  predictedType: CandidateType;
  isHypothesis?: boolean;
  reason: string;
  onHand?: number | null;
  onsetEarliest?: string | null;
  onsetMostLikely?: string | null;
  onsetLatest?: string | null;
  estimatedLostUnits?: number | null;
  causeHypothesis?: CauseHypothesis | null;
  verdict?: VerdictChoice | null;
  onInspect?: () => void;
  scoreExplanation?: string;
}

const VERDICT_BADGE_META: Record<
  VerdictChoice,
  { label: string; tone: "danger" | "ok" | "amber" }
> = {
  found_phantom: { label: "VERIFIED PHANTOM", tone: "danger" },
  not_phantom: { label: "NOT A PHANTOM", tone: "ok" },
  unsure: { label: "UNSURE", tone: "amber" },
};

export function PriceTagRow({
  rank,
  skuId,
  skuName,
  category,
  confidence,
  predictedType,
  isHypothesis = false,
  reason,
  onHand = null,
  onsetEarliest = null,
  onsetMostLikely = null,
  onsetLatest = null,
  estimatedLostUnits = null,
  causeHypothesis = null,
  verdict = null,
  onInspect,
  scoreExplanation = "Calibrated hit-chance score on dev stores when learned; deterministic suspicion score in fixtures (never treat an uncalibrated score as a probability).",
}: PriceTagRowProps) {
  const { bar } = typeBadgeClasses(predictedType);
  const rankCode = String(rank).padStart(2, "0");

  const stockDisplay =
    onHand !== null ? `${onHand} units` : "Not available in this data source";
  const onsetDisplay = onsetMostLikely
    ? onsetEarliest && onsetLatest
      ? `${onsetMostLikely} (${onsetEarliest}..${onsetLatest})`
      : onsetMostLikely
    : "Not available in this data source";
  const lostDisplay =
    estimatedLostUnits !== null
      ? `~${estimatedLostUnits.toFixed(1)} units`
      : "Not available in this data source";
  const hypothesisDisplay = causeHypothesis
    ? `${causeHypothesis.label} (hypothesis)`
    : "Not available in this data source";

  return (
    <article
      className={[
        "group relative flex flex-col overflow-hidden",
        "rounded-[var(--pr-radius-md)] border border-[var(--pr-surface-card-border)]",
        "bg-[var(--pr-surface-card)] shadow-[var(--pr-shadow-sm)]",
        "transition-colors hover:border-[var(--pr-surface-input-border)] hover:bg-[var(--pr-surface-row-active)]",
        "sm:flex-row sm:items-stretch",
      ].join(" ")}
      data-testid="price-tag-row"
    >
      {/* Left 3px semantic signal stripe */}
      <span
        aria-hidden="true"
        className={["h-1 w-full shrink-0 sm:h-auto sm:w-1.5", bar].join(" ")}
      />

      {/* Perforated rank ticket stub */}
      <div
        className={[
          "flex items-center justify-between gap-2 px-4 pt-2.5 sm:w-20 sm:shrink-0",
          "sm:flex-col sm:justify-center sm:border-r sm:border-dashed sm:border-[var(--pr-surface-card-border)] sm:px-3 sm:py-3",
        ].join(" ")}
      >
        <div className="flex items-baseline gap-1 sm:flex-col sm:items-center sm:gap-0">
          <span className="font-mono text-[10px] uppercase tracking-wider text-[var(--pr-text-muted)]">
            SLOT
          </span>
          <span className="font-mono text-lg font-bold tabular-nums text-[var(--pr-text-primary)]">
            #{rankCode}
          </span>
        </div>

        <div className="sm:hidden">
          <StampLabel type={predictedType} isHypothesis={isHypothesis} />
        </div>
      </div>

      {/* Main shelf label copy + structured operational metrics */}
      <div className="min-w-0 flex-1 px-4 py-3">
        <div className="flex flex-wrap items-center gap-x-2.5 gap-y-1">
          <span className="font-mono text-sm font-semibold tracking-tight text-[var(--pr-text-primary)]">
            {skuId}
          </span>
          {skuName && (
            <span className="truncate text-sm font-medium text-[var(--pr-text-primary)]">
              {skuName}
            </span>
          )}
          {category && (
            <span className="font-mono text-[11px] uppercase tracking-wide text-[var(--pr-text-muted)]">
              {category}
            </span>
          )}
          {verdict && (
            <StickerBadge tone={VERDICT_BADGE_META[verdict].tone}>
              {VERDICT_BADGE_META[verdict].label}
            </StickerBadge>
          )}
        </div>

        <p className="mt-1 break-words text-sm leading-snug text-[var(--pr-text-secondary)]">
          {reason}
        </p>

        {/* Shelf evidence line: stock, onset, lost units, hypothesis */}
        <dl className="mt-2.5 grid grid-cols-1 gap-x-4 gap-y-1.5 border-t border-dashed border-[var(--pr-surface-card-border)] pt-2 text-xs sm:grid-cols-2 lg:grid-cols-4">
          <div className="min-w-0">
            <dt className="font-mono text-[10px] uppercase tracking-wider text-[var(--pr-text-muted)]">
              System Stock
            </dt>
            <dd className="break-words font-mono text-[var(--pr-text-primary)]">
              {stockDisplay}
            </dd>
          </div>
          <div className="min-w-0">
            <dt className="font-mono text-[10px] uppercase tracking-wider text-[var(--pr-text-muted)]">
              Onset Estimate
            </dt>
            <dd className="break-words font-mono text-[var(--pr-text-primary)]">
              {onsetDisplay}
            </dd>
          </div>
          <div className="min-w-0">
            <dt className="font-mono text-[10px] uppercase tracking-wider text-[var(--pr-text-muted)]">
              Units Lost
            </dt>
            <dd className="break-words font-mono text-[var(--pr-text-primary)]">
              {lostDisplay}
            </dd>
          </div>
          <div className="min-w-0">
            <dt className="font-mono text-[10px] uppercase tracking-wider text-[var(--pr-text-muted)]">
              Cause Hypothesis
            </dt>
            <dd className="line-clamp-2 text-[var(--pr-text-secondary)]">
              {hypothesisDisplay}
            </dd>
          </div>
        </dl>
      </div>

      {/* Right classification + calibrated score gauge + inspect trigger */}
      <div
        className={[
          "flex flex-wrap items-center justify-between gap-2.5 border-t border-[var(--pr-surface-card-border)]",
          "bg-[var(--pr-surface-card-muted)] px-4 py-2.5",
          "sm:w-64 sm:shrink-0 sm:flex-col sm:items-end sm:justify-center sm:border-l sm:border-t-0 sm:bg-transparent sm:py-3",
        ].join(" ")}
      >
        <div className="hidden sm:block">
          <StampLabel type={predictedType} isHypothesis={isHypothesis} />
        </div>
        <div className="flex items-center gap-1">
          <ConfidenceBar value={confidence} />
          <InfoTooltip
            label={`Score details for ${skuId}`}
            content={scoreExplanation}
          />
        </div>
        {onInspect && (
          <button
            type="button"
            onClick={onInspect}
            aria-label={`Inspect ${skuId} sales vs stock chart`}
            className={[
              "inline-flex min-h-[40px] items-center gap-1.5 rounded-[var(--pr-radius-md)]",
              "border border-[var(--pr-surface-input-border)] bg-[var(--pr-surface-card)] px-3 py-1.5",
              "text-xs font-semibold text-[var(--pr-text-primary)] transition-colors",
              "hover:border-[var(--pr-brand-primary)] hover:bg-[var(--pr-brand-primary-bg)] hover:text-[var(--pr-brand-primary-ink)]",
            ].join(" ")}
          >
            <span>Inspect SKU</span>
            <Icon name="chevron-right" size={14} />
          </button>
        )}
      </div>
    </article>
  );
}
