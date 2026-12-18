"use client";

import { ActShellCard } from "./ActShellCard";
import type { LandingActProps } from "./types";

export function Act1({ isActive }: LandingActProps) {
  return (
    <ActShellCard
      actIndex={1}
      eyebrow="THE ERP BLIND SPOT"
      title="Six units on the ledger. Zero units on the hook."
      stampType="phantom"
      surfaceVar="--pr-surface-card"
      isActive={isActive}
    >
      <p>
        In a typical silent shelf failure (synthetic R1 example), ERP reports{" "}
        <strong className="font-mono text-[var(--pr-text-primary)]">
          on_hand = +6 units
        </strong>
        . Because system stock is above the reorder point, no purchase order is
        generated and the SKU stays active online.
      </p>
      <div className="grid grid-cols-3 gap-2 rounded-[var(--pr-radius-md)] border border-[var(--pr-surface-card-border)] bg-[var(--pr-surface-card-muted)] p-3 font-mono text-xs">
        <div>
          <span className="block text-[10px] uppercase text-[var(--pr-text-muted)]">
            System Stock
          </span>
          <strong className="text-[var(--pr-text-primary)]">+6 units</strong>
        </div>
        <div>
          <span className="block text-[10px] uppercase text-[var(--pr-text-muted)]">
            POS Scans
          </span>
          <strong className="text-[var(--pr-signal-phantom-fg)]">
            0 / day
          </strong>
        </div>
        <div>
          <span className="block text-[10px] uppercase text-[var(--pr-text-muted)]">
            Auto-Reorder
          </span>
          <strong className="text-[var(--pr-text-primary)]">Blocked</strong>
        </div>
      </div>
    </ActShellCard>
  );
}
