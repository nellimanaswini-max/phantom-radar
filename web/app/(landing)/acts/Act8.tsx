"use client";

import Link from "next/link";
import { useEffect, useRef } from "react";
import { StickerBadge } from "@/components/retail/StickerBadge";
import { Icon } from "@/components/ui/Icon";
import { attachMagneticHover } from "@/lib/magnetic";
import { ActShellCard } from "./ActShellCard";
import type { LandingActProps } from "./types";

export function Act8({ isActive, firstStoreId }: LandingActProps) {
  const ctaRef = useRef<HTMLAnchorElement | null>(null);
  const storeSlug = firstStoreId || "FX-STR-01";
  const todayHref = `/stores/${encodeURIComponent(storeSlug)}/today`;

  useEffect(() => {
    return attachMagneticHover(ctaRef.current, 0.2);
  }, []);

  return (
    <ActShellCard
      actIndex={8}
      eyebrow="OPEN TODAY'S WORKSPACE"
      title="Twenty prioritized shelf checks, ready before store open."
      surfaceVar="--pr-surface-page"
      isActive={isActive}
      wide
    >
      <p>
        Inspect every flagged SKU&apos;s 28-day sales-versus-stock curve, see
        causal onset windows, and record morning shelf verdicts with a live Fix
        card.
      </p>

      <div className="flex flex-wrap items-center gap-3 pt-1">
        <Link
          ref={ctaRef}
          data-testid="landing-final-cta"
          href={todayHref}
          className="inline-flex min-h-[48px] items-center gap-2 rounded-[var(--pr-radius-md)] bg-[var(--pr-brand-primary)] px-5 py-2.5 text-sm font-semibold text-[var(--pr-text-inverse)] transition-transform duration-150 hover:bg-[var(--pr-brand-primary-hover)] hover:no-underline"
        >
          <Icon name="clipboard-list" size={17} />
          <span>Open Today&apos;s 20 ({storeSlug})</span>
          <Icon name="chevron-right" size={17} />
        </Link>

        <Link
          href="/stores"
          className="inline-flex min-h-[48px] items-center gap-2 rounded-[var(--pr-radius-md)] border border-[var(--pr-surface-input-border)] bg-[var(--pr-surface-card)] px-4 py-2 text-sm font-semibold text-[var(--pr-text-primary)] hover:bg-[var(--pr-surface-card-muted)] hover:no-underline"
        >
          <Icon name="store" size={16} />
          <span>Browse Store Preview</span>
        </Link>

        <Link
          href="/tour"
          className="inline-flex min-h-[48px] items-center gap-2 rounded-[var(--pr-radius-md)] border border-[var(--pr-surface-input-border)] bg-[var(--pr-surface-card)] px-4 py-2 text-sm font-semibold text-[var(--pr-text-primary)] hover:bg-[var(--pr-surface-card-muted)] hover:no-underline"
        >
          <Icon name="eye" size={16} />
          <span>Guided Tour</span>
        </Link>
      </div>

      <div className="pt-1">
        <StickerBadge tone="paper">
          STANDALONE DEMO · NO BACKEND REQUIRED
        </StickerBadge>
      </div>
    </ActShellCard>
  );
}
