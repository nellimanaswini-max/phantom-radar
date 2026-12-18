"use client";

import { StampLabel } from "@/components/retail/StampLabel";
import { ActShellCard } from "./ActShellCard";
import type { LandingActProps } from "./types";

export function Act4({ isActive }: LandingActProps) {
  return (
    <ActShellCard
      actIndex={4}
      eyebrow="TYPOLOGY & DECOY DEMOTION"
      title="Separate active phantom loss from chronic delisted silences."
      stampType="delisted"
      surfaceVar="--pr-surface-page"
      isActive={isActive}
    >
      <p>
        Range-delisted SKUs sit flat across the chain for weeks (median{" "}
        <strong>37 days</strong> in synthetic dev stores) and waste precious
        store-walk slots if ranked ahead of urgent breaks.
      </p>
      <div className="space-y-2 rounded-[var(--pr-radius-md)] border border-[var(--pr-surface-card-border)] bg-[var(--pr-surface-card)] p-3 text-xs">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <StampLabel type="phantom" />
          <span className="font-mono text-[var(--pr-text-primary)]">
            Empty facing despite positive ERP stock
          </span>
        </div>
        <div className="flex flex-wrap items-center justify-between gap-2">
          <StampLabel type="misplaced" isHypothesis />
          <span className="font-mono text-[var(--pr-text-primary)]">
            Operational hypothesis (no RFID/planogram)
          </span>
        </div>
        <div className="flex flex-wrap items-center justify-between gap-2">
          <StampLabel type="delisted" />
          <span className="font-mono text-[var(--pr-text-primary)]">
            Demoted (<code className="font-bold">0.0005</code> unseen CV share
            vs <code className="font-bold">0.0520</code> baseline)
          </span>
        </div>
      </div>
    </ActShellCard>
  );
}
