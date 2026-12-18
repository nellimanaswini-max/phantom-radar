/**
 * Scroll-scrubbed dual CatmullRomCurve3 camera rail + named act ranges.
 *
 * Shared table (`ACT_RANGES`) defines named progress acts so `/stage-lab`,
 * the landing story (Prompt 17), and the store twin (Prompt 18) use one source
 * of truth.
 */
import { CatmullRomCurve3, Vector3 } from "three";
import {
  ACT_RANGES,
  type ActId,
  type ActRange,
  clampProgress,
  getActForProgress,
} from "@/three/cameraPresets";

export { ACT_RANGES, clampProgress, getActForProgress };
export type { ActId, ActRange };

export interface CameraRail {
  readonly positionCurve: CatmullRomCurve3;
  readonly targetCurve: CatmullRomCurve3;
}

export function createCameraRail(): CameraRail {
  const positionCurve = new CatmullRomCurve3(
    [
      new Vector3(-3.8, 2.8, 9.6),
      new Vector3(-1.2, 2.5, 8.2),
      new Vector3(1.8, 2.2, 6.8),
      new Vector3(3.4, 2.6, 8.4),
      new Vector3(0.4, 3.1, 9.8),
    ],
    false,
    "catmullrom",
    0.5,
  );

  const targetCurve = new CatmullRomCurve3(
    [
      new Vector3(-1.2, 0.5, 0),
      new Vector3(-0.4, 0.6, 0),
      new Vector3(0.6, 0.55, 0),
      new Vector3(0.9, 0.45, 0),
      new Vector3(0.0, 0.6, 0),
    ],
    false,
    "catmullrom",
    0.5,
  );

  return { positionCurve, targetCurve };
}

/** 9-act landing camera spline matching docs/plans/landing-choreography.md */
export function createLandingCameraRail(): CameraRail {
  const positionCurve = new CatmullRomCurve3(
    [
      new Vector3(-4.4, 3.0, 10.2), // Act 0: wide dispatch overview
      new Vector3(-2.8, 2.7, 9.0), // Act 1: ERP blind spot push-in
      new Vector3(-1.1, 2.4, 7.8), // Act 2: Causal <= D-1 bay
      new Vector3(0.6, 2.2, 6.9), // Act 3: Log-odds onset sweep
      new Vector3(2.1, 2.3, 6.7), // Act 4: Typology & decoys
      new Vector3(2.9, 2.4, 7.4), // Act 5: Hero phantom dissolve framing
      new Vector3(3.4, 2.8, 8.6), // Act 6: Gated CV evidence pullback
      new Vector3(1.6, 3.0, 9.4), // Act 7: Fix & impact sweep
      new Vector3(0.2, 3.1, 9.8), // Act 8: Settled product handoff
    ],
    false,
    "catmullrom",
    0.5,
  );

  const targetCurve = new CatmullRomCurve3(
    [
      new Vector3(-0.8, 0.7, 0.0),
      new Vector3(-0.5, 0.65, 0.0),
      new Vector3(-0.1, 0.6, 0.0),
      new Vector3(0.3, 0.55, 0.0),
      new Vector3(0.6, 0.55, 0.0),
      new Vector3(0.5, 0.5, 0.0),
      new Vector3(0.3, 0.55, 0.0),
      new Vector3(0.1, 0.6, 0.0),
      new Vector3(0.0, 0.6, 0.0),
    ],
    false,
    "catmullrom",
    0.5,
  );

  return { positionCurve, targetCurve };
}

export interface RailSampleResult {
  readonly progress: number;
  readonly act: ActRange;
}

export function sampleCameraRail(
  rail: CameraRail,
  rawProgress: number,
  outPosition: Vector3,
  outTarget: Vector3,
): RailSampleResult {
  const progress = clampProgress(rawProgress);
  rail.positionCurve.getPointAt(progress, outPosition);
  rail.targetCurve.getPointAt(progress, outTarget);
  return {
    progress,
    act: getActForProgress(progress),
  };
}
