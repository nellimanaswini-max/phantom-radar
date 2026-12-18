"use client";

import { ActShellCard } from "./ActShellCard";
import type { LandingActProps } from "./types";

export function Act3({ isActive }: LandingActProps) {
  return (
    <ActShellCard
      actIndex={3}
      eyebrow="TWO-STATE LOG-ODDS HMM"
      title="Unclipped suspicion tracks the silent stretch to its onset date."
      stampType="misplaced"
      isHypothesis
      surfaceVar="--pr-surface-tape"
      isActive={isActive}
    >
      <p>
        Each quiet day with positive <code className="font-mono">on_hand</code>{" "}
        shifts the shelf state upward in continuous log-odds space instead of
        clipping probability at <code className="font-mono">1.0000</code>,
        preventing fast-moving staples from tying at the top of the list.
      </p>
      <div className="rounded-[var(--pr-radius-md)] border border-[var(--pr-surface-tape-border)] bg-[var(--pr-surface-card)] p-3 font-mono text-xs text-[var(--pr-text-primary)]">
        Any real sale (<code className="font-bold">units_sold &gt; 0</code>) or
        genuine <code className="font-bold">on_hand &lt;= 0</code> immediately
        resets suspicion to zero and closes the onset window.
      </div>
    </ActShellCard>
  );
}
