"use client";

import { StickerBadge } from "@/components/retail/StickerBadge";
import { ActShellCard } from "./ActShellCard";
import type { LandingActProps } from "./types";

export function Act6({ isActive }: LandingActProps) {
  return (
    <ActShellCard
      actIndex={6}
      eyebrow="GATED EVIDENCE · SYNTHETIC R1 PACK"
      title="Calibrated LightGBM ranker beats the baseline across every store format."
      surfaceVar="--pr-surface-card-muted"
      isActive={isActive}
    >
      <p>
        Measured strictly on held-out unseen dev stores ({" "}
        <code className="font-mono">2026-07-26..2026-09-02</code>, synthetic R1
        pack). Only learned predictions calibrated with out-of-fold Platt
        scaling carry probability phrasing; uncalibrated runs display suspicion
        scores.
      </p>

      <div className="overflow-x-auto rounded-[var(--pr-radius-md)] border border-[var(--pr-surface-card-border)] bg-[var(--pr-surface-card)]">
        <table className="w-full text-left font-mono text-xs">
          <thead>
            <tr className="border-b border-[var(--pr-surface-card-border)] bg-[var(--pr-surface-page)] text-[10px] uppercase text-[var(--pr-text-muted)]">
              <th className="px-3 py-2">Variant</th>
              <th className="px-3 py-2">Unseen p@20</th>
              <th className="px-3 py-2">95% CI</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-[var(--pr-surface-card-border)] text-[var(--pr-text-primary)]">
            <tr>
              <td className="px-3 py-2">Official N=7 Baseline</td>
              <td className="px-3 py-2">0.3965</td>
              <td className="px-3 py-2 text-[var(--pr-text-muted)]">
                [0.3527, 0.4399]
              </td>
            </tr>
            <tr>
              <td className="px-3 py-2">Causal HMM Rules</td>
              <td className="px-3 py-2">0.4466</td>
              <td className="px-3 py-2 text-[var(--pr-text-muted)]">
                [0.3949, 0.4975]
              </td>
            </tr>
            <tr className="bg-[var(--pr-brand-primary-bg)] font-bold text-[var(--pr-brand-primary-ink)]">
              <td className="px-3 py-2">Gated Learned (CV)</td>
              <td className="px-3 py-2">0.5064</td>
              <td className="px-3 py-2">[0.4523, 0.5649]</td>
            </tr>
          </tbody>
        </table>
      </div>
      <StickerBadge tone="paper">PUBLIC SYNTHETIC DEV LABELS</StickerBadge>
    </ActShellCard>
  );
}
