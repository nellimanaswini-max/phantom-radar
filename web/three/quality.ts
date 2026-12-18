/**
 * Quality tier selection, per-tier hardware budgets, and automatic downgrade monitor.
 *
 * Rules (RULES §F36):
 *  - Four tiers: `high`, `medium`, `low`, `static`.
 *  - Automatic step-down (one tier at a time, never upgrades within a session).
 *  - `static` renders NO WebGL canvas and stays a complete designed page.
 */

export type QualityTier = "high" | "medium" | "low" | "static";

export interface TierBudget {
  readonly tier: QualityTier;
  readonly dprCap: number;
  readonly maxInstances: number;
  readonly postprocessing: boolean;
  readonly shadows: boolean;
}

export const TIER_BUDGETS: Record<QualityTier, TierBudget> = {
  high: {
    tier: "high",
    dprCap: 2,
    maxInstances: 1200,
    postprocessing: true,
    shadows: false, // procedural contact shadow planes used across all tiers
  },
  medium: {
    tier: "medium",
    dprCap: 1.5,
    maxInstances: 800,
    postprocessing: false,
    shadows: false,
  },
  low: {
    tier: "low",
    dprCap: 1,
    maxInstances: 300,
    postprocessing: false,
    shadows: false,
  },
  static: {
    tier: "static",
    dprCap: 1,
    maxInstances: 0,
    postprocessing: false,
    shadows: false,
  },
};

export interface HardwareHints {
  readonly prefersReducedMotion?: boolean;
  readonly webglAvailable?: boolean;
  readonly saveData?: boolean;
  readonly deviceMemoryGb?: number;
  readonly hardwareConcurrency?: number;
  readonly isCoarsePointer?: boolean;
}

export function detectHardwareHints(): HardwareHints {
  if (typeof window === "undefined") {
    return { webglAvailable: true, prefersReducedMotion: false };
  }

  const prefersReducedMotion =
    typeof window.matchMedia === "function" &&
    window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  const isCoarsePointer =
    typeof window.matchMedia === "function" &&
    window.matchMedia("(pointer: coarse)").matches;

  const nav = navigator as Navigator & {
    deviceMemory?: number;
    connection?: { saveData?: boolean };
  };

  let webglAvailable = false;
  try {
    const canvas = document.createElement("canvas");
    webglAvailable = Boolean(
      canvas.getContext("webgl2") ||
      canvas.getContext("webgl") ||
      canvas.getContext("experimental-webgl"),
    );
  } catch {
    webglAvailable = false;
  }

  return {
    prefersReducedMotion,
    webglAvailable,
    saveData: Boolean(nav.connection?.saveData),
    deviceMemoryGb: nav.deviceMemory,
    hardwareConcurrency: nav.hardwareConcurrency,
    isCoarsePointer,
  };
}

export function selectInitialTier(hints: HardwareHints): QualityTier {
  if (hints.prefersReducedMotion || hints.webglAvailable === false) {
    return "static";
  }
  if (
    hints.saveData ||
    (hints.deviceMemoryGb !== undefined && hints.deviceMemoryGb <= 2) ||
    (hints.hardwareConcurrency !== undefined && hints.hardwareConcurrency <= 2)
  ) {
    return "low";
  }
  if (
    hints.isCoarsePointer ||
    (hints.deviceMemoryGb !== undefined && hints.deviceMemoryGb <= 4)
  ) {
    return "medium";
  }
  return "high";
}

const TIER_ORDER: readonly QualityTier[] = ["high", "medium", "low", "static"];

/** Downgrades strictly one tier at a time; never upgrades. */
export function downgradeTier(current: QualityTier): QualityTier {
  const idx = TIER_ORDER.indexOf(current);
  if (idx < 0 || idx >= TIER_ORDER.length - 1) {
    return "static";
  }
  return TIER_ORDER[idx + 1];
}

export class FrameBudgetMonitor {
  private samples: number[] = [];
  private readonly windowSize: number;
  private readonly thresholdMs: number;

  constructor(windowSize = 15, thresholdMs = 36) {
    this.windowSize = windowSize;
    this.thresholdMs = thresholdMs;
  }

  /**
   * Record an active rendered frame duration in ms.
   * Large gaps (> 250ms, e.g. demand pause or tab hidden) are ignored.
   * Returns `true` when the rolling average breaches `thresholdMs`.
   */
  recordFrame(deltaMs: number): boolean {
    if (!Number.isFinite(deltaMs) || deltaMs <= 0 || deltaMs > 250) {
      return false;
    }
    this.samples.push(deltaMs);
    if (this.samples.length > this.windowSize) {
      this.samples.shift();
    }
    if (this.samples.length < this.windowSize) {
      return false;
    }
    const avg =
      this.samples.reduce((sum, val) => sum + val, 0) / this.samples.length;
    if (avg > this.thresholdMs) {
      this.samples = [];
      return true;
    }
    return false;
  }

  reset(): void {
    this.samples = [];
  }
}
