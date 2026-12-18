"use client";

import { StampLabel } from "@/components/retail/StampLabel";
import { StickerBadge } from "@/components/retail/StickerBadge";
import { Icon } from "@/components/ui/Icon";
import { ActShellCard } from "./ActShellCard";
import type { LandingActProps } from "./types";

const SAMPLE_SHELF_SLOTS: ReadonlyArray<{
  index: number;
  label: string;
  code: string;
}> = [
  { index: 0, label: "Bay A-04", code: "FX-SKU-0104" },
  { index: 1, label: "Bay B-02", code: "FX-SKU-0117" },
  { index: 2, label: "Bay C-01", code: "FX-SKU-0122" },
  { index: 3, label: "Bay D-06", code: "FX-SKU-0139" },
];

export function Act5({
  isActive,
  forceStaticFallback,
  selectedTag,
  onSelectPresetBox,
}: LandingActProps) {
  const tagType =
    selectedTag.state === 1
      ? "phantom"
      : selectedTag.state === 2
        ? "misplaced"
        : selectedTag.state === 3
          ? "delisted"
          : "";

  return (
    <ActShellCard
      actIndex={5}
      eyebrow="HERO REVEAL — PHANTOM DISSOLVE"
      title="Solid clay dissolves away, leaving a dotted outline where stock should sit."
      stampType="phantom"
      surfaceVar="--pr-surface-card"
      pinDesktopAttr="act-5"
      isActive={isActive}
      wide
    >
      <p>
        Watch the terracotta shelf cartons dissolve along a 3D noise threshold
        as the bay glides past. Only the dotted missing-stock shell and ambient
        contact shadow remain — making the ERP-versus-shelf gap immediately
        visible.
      </p>

      {/* Interactive Retail Price-Tag Card (updated by 3D box hover/tap or sample buttons) */}
      <div
        data-testid="landing-price-tag-card"
        className="rounded-[var(--pr-radius-md)] border-2 border-dashed border-[var(--pr-signal-phantom-border)] bg-[var(--pr-surface-page)] p-4"
      >
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-dashed border-[var(--pr-surface-card-border)] pb-2.5">
          <div className="flex items-center gap-2">
            <Icon
              name="tag"
              size={15}
              className="text-[var(--pr-brand-primary)]"
            />
            <span className="font-mono text-sm font-bold text-[var(--pr-text-primary)]">
              {selectedTag.skuId}
            </span>
            <span className="text-xs font-medium text-[var(--pr-text-secondary)]">
              · {selectedTag.skuName}
            </span>
          </div>
          <div className="flex items-center gap-1.5">
            <StampLabel type={tagType} isHypothesis={selectedTag.state === 2} />
            <StickerBadge tone="amber">SYNTHETIC EXAMPLE</StickerBadge>
          </div>
        </div>

        <dl className="mt-3 grid grid-cols-2 gap-3 font-mono text-xs sm:grid-cols-4">
          <div>
            <dt className="text-[10px] uppercase text-[var(--pr-text-muted)]">
              Bay
            </dt>
            <dd className="font-semibold text-[var(--pr-text-primary)]">
              {selectedTag.bayLocation}
            </dd>
          </div>
          <div>
            <dt className="text-[10px] uppercase text-[var(--pr-text-muted)]">
              ERP On-Hand
            </dt>
            <dd className="font-semibold text-[var(--pr-text-primary)]">
              +{selectedTag.systemOnHand} units
            </dd>
          </div>
          <div>
            <dt className="text-[10px] uppercase text-[var(--pr-text-muted)]">
              Zero-Sale Run
            </dt>
            <dd className="font-semibold text-[var(--pr-signal-phantom-fg)]">
              {selectedTag.recentZeroDays} days
            </dd>
          </div>
          <div>
            <dt className="text-[10px] uppercase text-[var(--pr-text-muted)]">
              Tag MRP
            </dt>
            <dd className="font-semibold text-[var(--pr-text-primary)]">
              INR {selectedTag.unitPriceInr}
            </dd>
          </div>
        </dl>

        <p className="mt-2.5 text-xs text-[var(--pr-text-secondary)]">
          {selectedTag.note}
        </p>

        {/* Keyboard & touch-safe carton selector (works identically in static tier) */}
        <div className="mt-3 flex flex-wrap items-center gap-2 border-t border-[var(--pr-surface-card-border)] pt-3">
          <span className="font-mono text-[10px] font-semibold uppercase tracking-wider text-[var(--pr-text-muted)]">
            {forceStaticFallback
              ? "Inspect synthetic carton:"
              : "Hover/tap 3D box or pick slot:"}
          </span>
          {SAMPLE_SHELF_SLOTS.map((slot) => (
            <button
              key={slot.code}
              type="button"
              onClick={() => onSelectPresetBox(slot.index)}
              className="min-h-[44px] rounded-[var(--pr-radius-sm)] border border-[var(--pr-surface-input-border)] bg-[var(--pr-surface-card)] px-3 py-1.5 font-mono text-xs font-medium text-[var(--pr-text-primary)] transition-colors hover:border-[var(--pr-brand-primary)] hover:bg-[var(--pr-brand-primary-bg)] focus-visible:outline-2 focus-visible:outline-[var(--pr-brand-primary)]"
            >
              {slot.code} ({slot.label})
            </button>
          ))}
        </div>
      </div>

      {/* Still 2D architectural schematic for static tier / accessibility */}
      {forceStaticFallback && (
        <div
          data-testid="landing-static-dissolve-still"
          className="flex items-center justify-between gap-4 rounded-[var(--pr-radius-md)] border border-[var(--pr-surface-card-border)] bg-[var(--pr-surface-card-muted)] p-3"
        >
          <svg
            width="112"
            height="64"
            viewBox="0 0 112 64"
            role="img"
            aria-label="Static diagram: intact carton next to dissolved phantom carton outline and contact shadow"
            className="shrink-0"
          >
            <ellipse
              cx="30"
              cy="54"
              rx="18"
              ry="4"
              fill="var(--pr-neutral-300)"
            />
            <rect
              x="14"
              y="14"
              width="32"
              height="36"
              rx="3"
              fill="var(--pr-signal-misplaced-fg)"
            />
            <ellipse
              cx="80"
              cy="54"
              rx="18"
              ry="4"
              fill="var(--pr-neutral-300)"
            />
            <rect
              x="64"
              y="14"
              width="32"
              height="36"
              rx="3"
              fill="var(--pr-signal-phantom-bg)"
              stroke="var(--pr-signal-phantom-fg)"
              strokeWidth="2"
              strokeDasharray="4 3"
            />
          </svg>
          <p className="text-xs text-[var(--pr-text-secondary)]">
            Static tier diagram: solid clay carton alongside dissolved dotted
            phantom shell over its retained contact shadow.
          </p>
        </div>
      )}
    </ActShellCard>
  );
}
