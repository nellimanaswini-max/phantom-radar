import fs from "node:fs";
import path from "node:path";
import { Vector3 } from "three";
import { describe, expect, it } from "vitest";
import { isMagneticEnabled } from "@/lib/magnetic";
import {
  getLandingActForProgress,
  isMotionRouteOptedIn,
  LANDING_ACT_RANGES,
  resolveRoutePreset,
} from "@/three/cameraPresets";
import {
  ACT_RANGES,
  clampProgress,
  createCameraRail,
  createLandingCameraRail,
  getActForProgress,
  sampleCameraRail,
} from "@/three/cameraRail";
import {
  downgradeTier,
  FrameBudgetMonitor,
  selectInitialTier,
  TIER_BUDGETS,
} from "@/three/quality";

describe("quality tier selection & budget monitor", () => {
  it("selects static for reduced motion or missing WebGL, low for constrained hardware, high for desktop", () => {
    expect(
      selectInitialTier({ prefersReducedMotion: true, webglAvailable: true }),
    ).toBe("static");
    expect(
      selectInitialTier({ prefersReducedMotion: false, webglAvailable: false }),
    ).toBe("static");
    expect(selectInitialTier({ webglAvailable: true, saveData: true })).toBe(
      "low",
    );
    expect(selectInitialTier({ webglAvailable: true, deviceMemoryGb: 2 })).toBe(
      "low",
    );
    expect(
      selectInitialTier({ webglAvailable: true, isCoarsePointer: true }),
    ).toBe("medium");
    expect(
      selectInitialTier({
        webglAvailable: true,
        deviceMemoryGb: 8,
        hardwareConcurrency: 8,
      }),
    ).toBe("high");
  });

  it("downgrades strictly one tier at a time and caps budgets per tier", () => {
    expect(downgradeTier("high")).toBe("medium");
    expect(downgradeTier("medium")).toBe("low");
    expect(downgradeTier("low")).toBe("static");
    expect(downgradeTier("static")).toBe("static");

    expect(TIER_BUDGETS.high.dprCap).toBe(2);
    expect(TIER_BUDGETS.high.maxInstances).toBe(1200);
    expect(TIER_BUDGETS.high.postprocessing).toBe(true);

    expect(TIER_BUDGETS.medium.dprCap).toBe(1.5);
    expect(TIER_BUDGETS.medium.maxInstances).toBe(800);
    expect(TIER_BUDGETS.medium.postprocessing).toBe(false);

    expect(TIER_BUDGETS.low.dprCap).toBe(1);
    expect(TIER_BUDGETS.low.maxInstances).toBe(300);
    expect(TIER_BUDGETS.low.postprocessing).toBe(false);
  });

  it("triggers downgrade only on sustained slow active frames, ignoring idle gaps", () => {
    const monitor = new FrameBudgetMonitor(5, 36);
    expect(monitor.recordFrame(16)).toBe(false);
    expect(monitor.recordFrame(500)).toBe(false); // idle gap ignored
    for (let i = 0; i < 4; i += 1) {
      expect(monitor.recordFrame(38)).toBe(false); // [16,38,38,38,38] avg = 33.6 <= 36
    }
    expect(monitor.recordFrame(48)).toBe(true); // [38,38,38,38,48] avg = 40.0 > 36
  });
});

describe("camera rail & route presets", () => {
  it("clamps progress, maps acts cleanly, and returns zero NaNs at 0, 1, and out-of-range inputs", () => {
    expect(clampProgress(-0.5)).toBe(0);
    expect(clampProgress(Number.NaN)).toBe(0);
    expect(clampProgress(2.5)).toBe(1);

    const rail = createCameraRail();
    const pos = new Vector3();
    const target = new Vector3();

    for (const p of [-1, 0, 0.25, 0.5, 0.75, 1, 2, Number.NaN]) {
      const res = sampleCameraRail(rail, p, pos, target);
      expect(res.progress).toBeGreaterThanOrEqual(0);
      expect(res.progress).toBeLessThanOrEqual(1);
      expect(Number.isFinite(pos.x)).toBe(true);
      expect(Number.isFinite(pos.y)).toBe(true);
      expect(Number.isFinite(pos.z)).toBe(true);
      expect(Number.isFinite(target.x)).toBe(true);
      expect(Number.isFinite(target.y)).toBe(true);
      expect(Number.isFinite(target.z)).toBe(true);
    }

    expect(getActForProgress(0).id).toBe(ACT_RANGES[0].id);
    expect(getActForProgress(1).id).toBe(ACT_RANGES[ACT_RANGES.length - 1].id);

    // 9-act landing camera rail check
    const landingRail = createLandingCameraRail();
    for (const p of [0, 0.25, 0.6, 1]) {
      const res = sampleCameraRail(landingRail, p, pos, target);
      expect(res.progress).toBeGreaterThanOrEqual(0);
      expect(Number.isFinite(pos.x)).toBe(true);
      expect(Number.isFinite(target.x)).toBe(true);
    }
    expect(LANDING_ACT_RANGES).toHaveLength(9);
    expect(getLandingActForProgress(0).id).toBe("act-0");
    expect(getLandingActForProgress(0.6).id).toBe("act-5");
    expect(getLandingActForProgress(1).id).toBe("act-8");
  });

  it("parks quiet routes (/stores, Today's 20, /skeleton) and opts in / and /stage-lab", () => {
    expect(resolveRoutePreset("/stores").active).toBe(false);
    expect(isMotionRouteOptedIn("/stores")).toBe(false);
    expect(resolveRoutePreset("/stores/FX-STR-01/today").active).toBe(false);
    expect(isMotionRouteOptedIn("/stores/FX-STR-01/today")).toBe(false);
    expect(resolveRoutePreset("/skeleton").active).toBe(false);
    expect(resolveRoutePreset("/").active).toBe(true);
    expect(isMotionRouteOptedIn("/")).toBe(true);
    expect(resolveRoutePreset("/stores/FX-STR-01/twin").active).toBe(true);
    expect(isMotionRouteOptedIn("/stores/FX-STR-01/twin")).toBe(false);
    expect(resolveRoutePreset("/stage-lab").active).toBe(true);
    expect(isMotionRouteOptedIn("/stage-lab")).toBe(true);
  });

  it("keeps landing acts strictly decoupled from local CSV/real data hooks", () => {
    const landingDir = path.resolve(__dirname, "../../app/(landing)");
    const files = fs
      .readdirSync(landingDir, { recursive: true })
      .map((f) => path.join(landingDir, String(f)))
      .filter((p) => p.endsWith(".ts") || p.endsWith(".tsx"));

    for (const f of files) {
      const src = fs.readFileSync(f, "utf8");
      expect(src).not.toMatch(
        /localProvider|useDailyList|useSkuSeries|useCandidate|useImpact/,
      );
    }
  });
});

describe("magnetic hover helper", () => {
  it("disables on touch/coarse pointers and prefers-reduced-motion", () => {
    expect(isMagneticEnabled({ isCoarsePointer: true })).toBe(false);
    expect(isMagneticEnabled({ maxTouchPoints: 5 })).toBe(false);
    expect(isMagneticEnabled({ prefersReducedMotion: true })).toBe(false);
    expect(
      isMagneticEnabled({
        isCoarsePointer: false,
        maxTouchPoints: 0,
        prefersReducedMotion: false,
      }),
    ).toBe(true);
  });
});
