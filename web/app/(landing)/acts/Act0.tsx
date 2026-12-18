"use client";

import Link from "next/link";
import { BarcodeDivider } from "@/components/retail/BarcodeDivider";
import { StickerBadge } from "@/components/retail/StickerBadge";
import { TapeStrip } from "@/components/retail/TapeStrip";
import { Icon } from "@/components/ui/Icon";
import { RevealText } from "@/components/ui/RevealText";
import type { LandingActProps } from "./types";

export function Act0({
  isActive,
  forceStaticFallback,
  firstStoreId,
}: LandingActProps) {
  const safeStore = encodeURIComponent(firstStoreId || "FX-STR-01");

  return (
    <section
      id="landing-act-0"
      data-testid="landing-act-0"
      data-act-index={0}
      aria-labelledby="landing-hero-heading"
      className="pointer-events-auto scroll-mt-24 space-y-5"
    >
      <TapeStrip
        icon="tag"
        label="SYNTHETIC R1 SHOWCASE — 25 synthetic stores · 20 shelf slots/store/day · DOM-first & static-safe"
      >
        <StickerBadge tone="amber">SYNTHETIC FIGURES</StickerBadge>
      </TapeStrip>

      <div
        className={[
          "max-w-xl rounded-[var(--pr-radius-lg)] border bg-[var(--pr-surface-card)] p-5 shadow-[var(--pr-shadow-md)] sm:p-7",
          isActive
            ? "border-[var(--pr-brand-primary)]"
            : "border-[var(--pr-surface-card-border)]",
        ].join(" ")}
      >
        <div className="flex flex-wrap items-center gap-2">
          <StickerBadge tone="paper" icon="store">
            PHANTOM STOCK-OUT RADAR
          </StickerBadge>
          <StickerBadge tone="steel">PRE-OPEN SHELF DISPATCH</StickerBadge>
        </div>

        <RevealText
          as="h1"
          id="landing-hero-heading"
          className="mt-4 text-3xl font-extrabold tracking-tight text-[var(--pr-text-primary)] sm:text-4xl"
          lines={[
            "Find the products your ERP says are in stock,",
            "but customers cannot buy.",
          ]}
        />

        <p className="mt-3 text-sm leading-relaxed text-[var(--pr-text-secondary)] sm:text-base">
          When inventory reads positive on paper while the physical facing sits
          empty, automated replenishment stops. Scroll through nine short acts
          to see how strictly causal detection flags up to{" "}
          <strong className="font-semibold text-[var(--pr-text-primary)]">
            20 SKUs per store
          </strong>{" "}
          before morning doors open.
        </p>

        <div className="mt-5 flex flex-wrap items-center gap-3">
          <Link
            href={`/stores/${safeStore}/today`}
            className="inline-flex min-h-[44px] items-center gap-2 rounded-[var(--pr-radius-md)] bg-[var(--pr-brand-primary)] px-4 py-2 text-sm font-semibold text-[var(--pr-text-inverse)] transition-colors hover:bg-[var(--pr-brand-primary-hover)] hover:no-underline"
          >
            <Icon name="clipboard-list" size={16} />
            <span>Jump to Today&apos;s 20 ({firstStoreId || "FX-STR-01"})</span>
            <Icon name="chevron-right" size={16} />
          </Link>
          <Link
            href="/stores"
            className="inline-flex min-h-[44px] items-center gap-2 rounded-[var(--pr-radius-md)] border border-[var(--pr-surface-input-border)] bg-[var(--pr-surface-card)] px-4 py-2 text-sm font-semibold text-[var(--pr-text-primary)] hover:bg-[var(--pr-surface-card-muted)] hover:no-underline"
          >
            <Icon name="eye" size={16} />
            <span>Store Preview</span>
          </Link>
        </div>

        <BarcodeDivider label="Scroll 9 Acts" code="ACT-00 // WIDE-AISLE" />

        {/* Static / reduced-motion visual anchor */}
        {forceStaticFallback && (
          <div
            data-testid="landing-static-hero-poster"
            className="mt-2 rounded-[var(--pr-radius-md)] border border-dashed border-[var(--pr-brand-primary-border)] bg-[var(--pr-surface-card-muted)] p-3 text-xs text-[var(--pr-text-secondary)]"
          >
            Static 2D Shelf Story active (no WebGL canvas loaded). Every shader
            state and price-tag inspection step below works directly in DOM.
          </div>
        )}
      </div>
    </section>
  );
}
