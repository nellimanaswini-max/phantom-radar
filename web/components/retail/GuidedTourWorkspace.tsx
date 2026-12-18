"use client";

import Link from "next/link";
import { type KeyboardEvent, useMemo, useRef, useState } from "react";
import { Button } from "@/components/Button";
import { useStoreShell } from "@/components/layout/StoreShellContext";
import { BarcodeDivider } from "@/components/retail/BarcodeDivider";
import { StampLabel } from "@/components/retail/StampLabel";
import { StickerBadge } from "@/components/retail/StickerBadge";
import { TapeStrip } from "@/components/retail/TapeStrip";
import { Icon, type IconName } from "@/components/ui/Icon";
import { useDailyList } from "@/lib/data/hooks";
import { useStageStatus } from "@/three/Stage";

interface TourStep {
  readonly id: string;
  readonly number: string;
  readonly title: string;
  readonly routeLabel: string;
  readonly href: string;
  readonly ctaLabel: string;
  readonly icon: IconName;
  readonly caption: string;
  readonly checkNote: string;
}

export function GuidedTourWorkspace() {
  const { source, stores, selectedStoreId, selectedStore } = useStoreShell();
  const { tier, setTier, forceStaticFallback, contextLost } = useStageStatus();

  const activeStoreId = selectedStoreId || stores[0]?.store_id || "FX-STR-01";
  const { data: dailyData } = useDailyList(activeStoreId);
  const firstSkuId = dailyData?.items[0]?.sku_id ?? "FX-SKU-001";

  const steps: readonly TourStep[] = useMemo(
    () => [
      {
        id: "landing",
        number: "01",
        title: "9-Act Story Landing",
        routeLabel: "/",
        href: "/",
        ctaLabel: "Open Landing Story",
        icon: "package",
        caption:
          "Scroll the 9-act retail brief showing how phantom stock-outs hide behind positive ERP inventory and inspect a synthetic carton tag in Act 5.",
        checkNote:
          "Confirm 3D cartons or the 2D static-tier dissolve illustration render with zero console errors.",
      },
      {
        id: "store",
        number: "02",
        title: "Store Preview & Format Selector",
        routeLabel: "/stores",
        href: "/stores",
        ctaLabel: "Open Store Preview",
        icon: "store",
        caption:
          "Compare stores across Hyper, Market, and Express formats, switch dispatch dates, and review the stamp totals across phantom, misplaced, and delisted.",
        checkNote: `Currently active store: ${activeStoreId}${selectedStore ? ` (${selectedStore.store_format}, ${selectedStore.region})` : ""}.`,
      },
      {
        id: "today",
        number: "03",
        title: "Today's 20 Ranked Checks",
        routeLabel: `/stores/${activeStoreId}/today`,
        href: `/stores/${encodeURIComponent(activeStoreId)}/today`,
        ctaLabel: "Open Today's 20",
        icon: "clipboard-list",
        caption:
          "Review the pre-open floor-walk list capped at at most 20 SKUs per store-day, filter by score floor, or export the list as formula-safe CSV.",
        checkNote:
          "Every row uses strictly causal <= D - 1 features and shows on-hand units, expected rate, and onset estimate.",
      },
      {
        id: "chart",
        number: "04",
        title: "SKU 28-Day Chart & Fix Card",
        routeLabel: `/stores/${activeStoreId}/today?sku=${firstSkuId}`,
        href: `/stores/${encodeURIComponent(activeStoreId)}/today?sku=${encodeURIComponent(firstSkuId)}`,
        ctaLabel: `Open SKU Chart (${firstSkuId})`,
        icon: "info",
        caption:
          "Inspect the 28-day ECharts sales-versus-stock trajectory, shaded causal onset window, cause hypotheses, and log an in-memory floor verdict.",
        checkNote:
          "Verdicts stay strictly in memory for the session (zero localStorage, IndexedDB, or cookies).",
      },
      {
        id: "twin",
        number: "05",
        title: "800-SKU Store Twin Wall",
        routeLabel: `/stores/${activeStoreId}/twin`,
        href: `/stores/${encodeURIComponent(activeStoreId)}/twin`,
        ctaLabel: "Open Store Twin",
        icon: "layers",
        caption:
          "Explore all 800 shelf slots with type and category filters, keyboard arrow-key navigation into the SKU drawer, and explicit filler provenance.",
        checkNote:
          "When WebGL is unavailable or reduced motion is enabled, the Store Twin runs cleanly in static 2D mode.",
      },
      {
        id: "provenance",
        number: "06",
        title: "Synthetic Data & Provenance Label",
        routeLabel: "/stores",
        href: "/stores",
        ctaLabel: "Verify Label on Store View",
        icon: "tag",
        caption:
          "Read the persistent provenance banner at the top of every page explaining whether bundled offline synthetic demo data, fixtures, or local CSV preview is active.",
        checkNote:
          "No hidden test labels or real store credentials exist anywhere in the frontend bundle.",
      },
    ],
    [activeStoreId, firstSkuId, selectedStore],
  );

  const [activeIndex, setActiveIndex] = useState<number>(0);
  const tabRefs = useRef<Array<HTMLButtonElement | null>>([]);
  const activeStep = steps[activeIndex] ?? steps[0];

  function selectStep(nextIndex: number, focusTab = false) {
    const clamped = Math.max(0, Math.min(steps.length - 1, nextIndex));
    setActiveIndex(clamped);
    if (focusTab) {
      tabRefs.current[clamped]?.focus();
    }
  }

  function handleTabKeyDown(e: KeyboardEvent<HTMLButtonElement>, idx: number) {
    if (e.key === "ArrowRight" || e.key === "ArrowDown") {
      e.preventDefault();
      selectStep((idx + 1) % steps.length, true);
    } else if (e.key === "ArrowLeft" || e.key === "ArrowUp") {
      e.preventDefault();
      selectStep((idx - 1 + steps.length) % steps.length, true);
    } else if (e.key === "Home") {
      e.preventDefault();
      selectStep(0, true);
    } else if (e.key === "End") {
      e.preventDefault();
      selectStep(steps.length - 1, true);
    }
  }

  const provenanceDescription =
    source === "demo"
      ? "Demo data: synthetic, offline — served from a committed static JSON snapshot bundled with the app. Zero runtime network requests and zero browser storage."
      : source === "local"
        ? "Local CSV preview — reading static JSON files exported by pnpm build:local-data from submission/R1_predictions.csv (synthetic R1 pack)."
        : "Synthetic fixtures — deterministic seeded PRNG fixtures (seed 20260903) for standalone UI development and tests.";

  return (
    <div className="space-y-6" data-testid="guided-tour-root">
      {/* Header Summary Card */}
      <section className="rounded-[var(--pr-radius-lg)] border border-[var(--pr-surface-card-border)] bg-[var(--pr-surface-card)] p-5 shadow-[var(--pr-shadow-sm)]">
        <div className="flex flex-col gap-4 lg:flex-row lg:items-start lg:justify-between">
          <div className="min-w-0 space-y-2">
            <div className="flex flex-wrap items-center gap-2">
              <StickerBadge tone="amber" icon="eye">
                GUIDED WALKTHROUGH · 6 STEPS
              </StickerBadge>
              <StickerBadge tone="paper">
                SOURCE: {source.toUpperCase()}
              </StickerBadge>
              <StickerBadge tone={forceStaticFallback ? "steel" : "ok"}>
                STAGE TIER: {tier.toUpperCase()}
                {forceStaticFallback ? " (2D STATIC)" : ""}
              </StickerBadge>
            </div>

            <h1 className="text-2xl font-bold tracking-tight text-[var(--pr-text-primary)] sm:text-3xl">
              Phantom Radar Guided Demo Tour
            </h1>

            <p className="max-w-2xl text-sm text-[var(--pr-text-secondary)]">
              Step through the complete retail workflow from the 9-act story
              landing to Today&apos;s 20, the 28-day SKU chart drawer, the
              800-SKU Store Twin, and the synthetic data provenance label. Use
              Tab, Enter, or Left/Right arrow keys on the step selector.
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <Button
              type="button"
              variant="secondary"
              size="md"
              data-testid="tour-prev-button"
              disabled={activeIndex === 0}
              onClick={() => selectStep(activeIndex - 1)}
            >
              Previous step
            </Button>
            <Button
              type="button"
              variant="primary"
              size="md"
              data-testid="tour-next-button"
              disabled={activeIndex === steps.length - 1}
              onClick={() => selectStep(activeIndex + 1)}
            >
              <span>Next step</span>
              <Icon name="chevron-right" size={16} />
            </Button>
          </div>
        </div>

        {/* Keyboard-operable step selector bar */}
        <div
          role="group"
          aria-label="Tour step selector"
          className="mt-4 grid grid-cols-2 gap-2 border-t border-dashed border-[var(--pr-surface-card-border)] pt-4 sm:grid-cols-3 lg:grid-cols-6"
        >
          {steps.map((step, idx) => {
            const isActive = idx === activeIndex;
            return (
              <button
                key={step.id}
                ref={(el) => {
                  tabRefs.current[idx] = el;
                }}
                type="button"
                aria-current={isActive ? "step" : undefined}
                data-testid={`tour-step-tab-${step.id}`}
                onClick={() => selectStep(idx)}
                onKeyDown={(e) => handleTabKeyDown(e, idx)}
                className={[
                  "flex min-h-[44px] flex-col items-start justify-center rounded-[var(--pr-radius-md)] border px-3 py-2 text-left transition-colors motion-reduce:transition-none",
                  "focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--pr-brand-primary)]",
                  isActive
                    ? "border-[var(--pr-brand-primary)] bg-[var(--pr-brand-primary-bg)] text-[var(--pr-brand-primary-ink)]"
                    : "border-[var(--pr-surface-card-border)] bg-[var(--pr-surface-card-muted)] text-[var(--pr-text-secondary)] hover:bg-[var(--pr-surface-row-active)] hover:text-[var(--pr-text-primary)]",
                ].join(" ")}
              >
                <span className="font-mono text-[10px] font-bold uppercase tracking-wider">
                  Step {step.number}
                </span>
                <span className="mt-0.5 line-clamp-1 text-xs font-semibold">
                  {step.title}
                </span>
              </button>
            );
          })}
        </div>
      </section>

      {/* Active Step Spotlight */}
      <section
        aria-live="polite"
        data-testid="tour-active-spotlight"
        className="rounded-[var(--pr-radius-lg)] border-2 border-[var(--pr-brand-primary-border)] bg-[var(--pr-surface-card)] p-5 shadow-[var(--pr-shadow-md)]"
      >
        <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
          <div className="min-w-0 space-y-1.5">
            <div className="flex flex-wrap items-center gap-2">
              <StickerBadge tone="amber" icon={activeStep.icon}>
                ACTIVE STEP {activeStep.number} OF 06
              </StickerBadge>
              <span className="break-all font-mono text-xs text-[var(--pr-text-muted)]">
                {activeStep.routeLabel}
              </span>
            </div>
            <h2 className="text-xl font-bold text-[var(--pr-text-primary)]">
              {activeStep.title}
            </h2>
            <p className="text-sm text-[var(--pr-text-secondary)]">
              {activeStep.caption}
            </p>
            <p className="font-mono text-xs text-[var(--pr-text-muted)]">
              {activeStep.checkNote}
            </p>
          </div>

          <div className="shrink-0">
            <Link
              href={activeStep.href}
              data-testid="tour-spotlight-open"
              className="inline-flex min-h-[44px] items-center gap-2 rounded-[var(--pr-radius-md)] bg-[var(--pr-brand-primary)] px-4 py-2.5 text-sm font-semibold text-[var(--pr-text-inverse)] transition-colors hover:bg-[var(--pr-brand-primary-hover)] hover:no-underline motion-reduce:transition-none"
            >
              <Icon name={activeStep.icon} size={16} />
              <span>{activeStep.ctaLabel}</span>
              <Icon name="chevron-right" size={16} />
            </Link>
          </div>
        </div>
      </section>

      <BarcodeDivider
        label="Complete 6-Step Tour Checklist"
        code={`TOUR // ${activeStoreId} · ${source.toUpperCase()}`}
      />

      {/* Ordered List of All 6 Walkthrough Steps */}
      <ol className="grid grid-cols-1 gap-4 md:grid-cols-2">
        {steps.map((step, idx) => {
          const isCurrent = idx === activeIndex;
          return (
            <li
              key={step.id}
              data-testid={`tour-card-${step.id}`}
              className={[
                "flex min-w-0 flex-col justify-between gap-4 rounded-[var(--pr-radius-lg)] border p-4 shadow-[var(--pr-shadow-sm)]",
                isCurrent
                  ? "border-[var(--pr-brand-primary)] bg-[var(--pr-surface-row-active)]"
                  : "border-[var(--pr-surface-card-border)] bg-[var(--pr-surface-card)]",
              ].join(" ")}
            >
              <div className="space-y-2">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="font-mono text-xs font-bold uppercase tracking-wider text-[var(--pr-brand-primary)]">
                    Step {step.number}
                  </span>
                  <span className="break-all font-mono text-[11px] text-[var(--pr-text-muted)]">
                    {step.routeLabel}
                  </span>
                </div>
                <h3 className="text-base font-bold text-[var(--pr-text-primary)]">
                  {step.title}
                </h3>
                <p className="text-sm leading-relaxed text-[var(--pr-text-secondary)]">
                  {step.caption}
                </p>
              </div>

              <div className="flex flex-wrap items-center justify-between gap-2 border-t border-dashed border-[var(--pr-surface-card-border)] pt-3">
                <button
                  type="button"
                  onClick={() => selectStep(idx)}
                  className="inline-flex min-h-[44px] items-center rounded-[var(--pr-radius-md)] border border-[var(--pr-surface-input-border)] bg-[var(--pr-surface-card)] px-3 py-1.5 text-xs font-semibold text-[var(--pr-text-primary)] hover:bg-[var(--pr-surface-card-muted)]"
                >
                  {isCurrent ? "Focused" : "Focus step"}
                </button>

                <Link
                  href={step.href}
                  data-testid={`tour-open-${step.id}`}
                  className="inline-flex min-h-[44px] items-center gap-1.5 rounded-[var(--pr-radius-md)] bg-[var(--pr-brand-primary)] px-3.5 py-2 text-xs font-semibold text-[var(--pr-text-inverse)] hover:bg-[var(--pr-brand-primary-hover)] hover:no-underline"
                >
                  <span>{step.ctaLabel}</span>
                  <Icon name="chevron-right" size={14} />
                </Link>
              </div>
            </li>
          );
        })}
      </ol>

      {/* Synthetic Provenance & WebGL Static-Tier Verification Box */}
      <section
        id="provenance-explainer"
        data-testid="tour-provenance-box"
        className="space-y-4 rounded-[var(--pr-radius-lg)] border border-[var(--pr-surface-card-border)] bg-[var(--pr-surface-card)] p-5 shadow-[var(--pr-shadow-sm)]"
      >
        <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
          <div className="space-y-1.5">
            <div className="flex flex-wrap items-center gap-2">
              <StampLabel type="phantom" />
              <StampLabel type="misplaced" isHypothesis />
              <StampLabel type="delisted" />
            </div>
            <h2 className="text-lg font-bold text-[var(--pr-text-primary)]">
              Synthetic Data Provenance &amp; WebGL Static Fallback Check
            </h2>
            <p className="text-sm text-[var(--pr-text-secondary)]">
              {provenanceDescription}
            </p>
          </div>
        </div>

        <TapeStrip
          icon="info"
          label={
            forceStaticFallback
              ? "Static 2D tier active — zero WebGL required, all screens remain interactive."
              : `WebGL tier "${tier}" active — click Verify Static 2D Tier to test WebGL-free fallback.`
          }
        >
          <span
            data-testid="tour-stage-tier"
            className="font-mono text-xs font-semibold"
          >
            tier={tier} · static={String(forceStaticFallback)} · contextLost=
            {String(contextLost)}
          </span>
        </TapeStrip>

        <div className="flex flex-wrap items-center gap-2">
          <Button
            type="button"
            variant="secondary"
            size="md"
            data-testid="tour-verify-static-tier"
            onClick={() => setTier("static")}
          >
            <Icon name="layers" size={15} />
            <span>Verify Static 2D Tier (No WebGL)</span>
          </Button>
          {forceStaticFallback && !contextLost && (
            <Button
              type="button"
              variant="ghost"
              size="md"
              data-testid="tour-restore-tier"
              onClick={() => setTier("medium")}
            >
              <span>Restore Medium 3D Tier</span>
            </Button>
          )}
        </div>
      </section>
    </div>
  );
}
