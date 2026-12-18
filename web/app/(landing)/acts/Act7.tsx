"use client";

import { StickerBadge } from "@/components/retail/StickerBadge";
import { ActShellCard } from "./ActShellCard";
import type { LandingActProps } from "./types";

export function Act7({ isActive }: LandingActProps) {
  return (
    <ActShellCard
      actIndex={7}
      eyebrow="FIX CARD & ASSUMPTION-TAGGED IMPACT"
      title="Reset phantom stock, verify once, and hold solved slots off tomorrow's list."
      surfaceVar="--pr-surface-tape"
      isActive={isActive}
    >
      <p>
        In interactive product mode (
        <code className="font-mono">recheck_days=7</code>), resting resolved
        shelves cuts daily list churn from <strong>85.03%</strong> to{" "}
        <strong>54.94%</strong> and lifts dev{" "}
        <code className="font-mono">precision@20</code> from{" "}
        <strong>0.4327</strong> to <strong>0.5507</strong>.
      </p>
      <div className="grid grid-cols-1 gap-2 rounded-[var(--pr-radius-md)] border border-[var(--pr-signal-ok-border)] bg-[var(--pr-signal-ok-bg)] p-3 text-xs text-[var(--pr-signal-ok-fg)] sm:grid-cols-2">
        <div>
          <span className="block font-mono text-[10px] uppercase">
            13 Dev Stores (Measured Synthetic)
          </span>
          <strong className="font-mono text-sm">INR 466,059 / yr net</strong>
        </div>
        <div>
          <span className="block font-mono text-[10px] uppercase">
            25-Store Chain (ASSUMPTION)
          </span>
          <strong className="font-mono text-sm">INR 896,268 / yr net</strong>
        </div>
      </div>
      <StickerBadge tone="amber">
        ASSUMPTION: STORE SIMILARITY SCALE 1.0
      </StickerBadge>
    </ActShellCard>
  );
}
