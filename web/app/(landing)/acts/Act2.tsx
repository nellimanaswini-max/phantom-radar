"use client";

import { StickerBadge } from "@/components/retail/StickerBadge";
import { ActShellCard } from "./ActShellCard";
import type { LandingActProps } from "./types";

export function Act2({ isActive }: LandingActProps) {
  return (
    <ActShellCard
      actIndex={2}
      eyebrow="STRICTLY CAUSAL <= D - 1"
      title="Estimate expected daily scans without ever peeking ahead."
      surfaceVar="--pr-surface-card-muted"
      pinDesktopAttr="act-2"
      isActive={isActive}
    >
      <p>
        For dispatch day <code className="font-mono">D</code>, Phantom Radar
        reads strictly history up through{" "}
        <code className="font-mono">D - 1</code>. Thin SKU histories shrink
        toward peer stores in the same format (<strong>Hyper</strong>,{" "}
        <strong>Market</strong>, <strong>Express</strong>) with format-specific
        weekday curves and Negative Binomial dispersion.
      </p>
      <ul className="space-y-1.5 text-xs text-[var(--pr-text-secondary)]">
        <li className="flex items-start gap-2">
          <StickerBadge tone="paper">RULE 1</StickerBadge>
          <span>
            Missing <code className="font-mono">on_hand_eod</code> is carried
            forward across feed drops; no record is never treated as zero sales.
          </span>
        </li>
        <li className="flex items-start gap-2">
          <StickerBadge tone="paper">RULE 2</StickerBadge>
          <span>
            Closed store-days (at least 10 active SKUs all scanning 0) and
            zero-stock days are excluded from phantom evidence.
          </span>
        </li>
      </ul>
    </ActShellCard>
  );
}
