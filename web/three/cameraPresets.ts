/**
 * Route-to-camera-preset map and Quiet Mode policy.
 *
 * Routes without an active 3D scene (such as `/`, `/stores/[id]/today`, `/skeleton`)
 * receive `active: false` ("parked" preset): the persistent canvas stays mounted
 * but hidden with `frameloop="never"`, burning zero GPU work.
 */

export type ActId = "signal" | "onset" | "dissolve" | "recovery";

export interface ActRange {
  readonly id: ActId;
  readonly label: string;
  readonly start: number;
  readonly end: number;
}

export const ACT_RANGES: readonly ActRange[] = [
  { id: "signal", label: "Act I · Silent Shelf Signal", start: 0.0, end: 0.25 },
  { id: "onset", label: "Act II · Onset Window", start: 0.25, end: 0.55 },
  {
    id: "dissolve",
    label: "Act III · Phantom Dissolve",
    start: 0.55,
    end: 0.82,
  },
  { id: "recovery", label: "Act IV · Check & Recovery", start: 0.82, end: 1.0 },
];

export function clampProgress(raw: number): number {
  if (!Number.isFinite(raw)) return 0;
  if (raw <= 0) return 0;
  if (raw >= 1) return 1;
  return raw;
}

export function getActForProgress(rawProgress: number): ActRange {
  const p = clampProgress(rawProgress);
  for (let i = 0; i < ACT_RANGES.length; i += 1) {
    const act = ACT_RANGES[i];
    const isLast = i === ACT_RANGES.length - 1;
    if (p >= act.start && (isLast ? p <= act.end : p < act.end)) {
      return act;
    }
  }
  return ACT_RANGES[0];
}

export type SceneId = "shelf-demo" | "landing-story" | "store-twin";

export interface LandingActRange {
  readonly id: string;
  readonly index: number;
  readonly title: string;
  readonly surfaceTokenVar:
    | "--pr-surface-page"
    | "--pr-surface-card"
    | "--pr-surface-card-muted"
    | "--pr-surface-tape";
  readonly start: number;
  readonly end: number;
}

export const LANDING_ACT_RANGES: readonly LandingActRange[] = [
  {
    id: "act-0",
    index: 0,
    title: "Hero Dispatch",
    surfaceTokenVar: "--pr-surface-page",
    start: 0.0,
    end: 0.11,
  },
  {
    id: "act-1",
    index: 1,
    title: "ERP Blind Spot",
    surfaceTokenVar: "--pr-surface-card",
    start: 0.11,
    end: 0.22,
  },
  {
    id: "act-2",
    index: 2,
    title: "Causal Filter",
    surfaceTokenVar: "--pr-surface-card-muted",
    start: 0.22,
    end: 0.33,
  },
  {
    id: "act-3",
    index: 3,
    title: "Log-Odds & Onset",
    surfaceTokenVar: "--pr-surface-tape",
    start: 0.33,
    end: 0.44,
  },
  {
    id: "act-4",
    index: 4,
    title: "Typology & Decoys",
    surfaceTokenVar: "--pr-surface-page",
    start: 0.44,
    end: 0.55,
  },
  {
    id: "act-5",
    index: 5,
    title: "Phantom Dissolve",
    surfaceTokenVar: "--pr-surface-card",
    start: 0.55,
    end: 0.68,
  },
  {
    id: "act-6",
    index: 6,
    title: "Gated Evidence",
    surfaceTokenVar: "--pr-surface-card-muted",
    start: 0.68,
    end: 0.79,
  },
  {
    id: "act-7",
    index: 7,
    title: "Fix & Rupee Impact",
    surfaceTokenVar: "--pr-surface-tape",
    start: 0.79,
    end: 0.9,
  },
  {
    id: "act-8",
    index: 8,
    title: "Open Today's 20",
    surfaceTokenVar: "--pr-surface-page",
    start: 0.9,
    end: 1.0,
  },
];

export function getLandingActForProgress(rawProgress: number): LandingActRange {
  const p = clampProgress(rawProgress);
  for (let i = 0; i < LANDING_ACT_RANGES.length; i += 1) {
    const act = LANDING_ACT_RANGES[i];
    const isLast = i === LANDING_ACT_RANGES.length - 1;
    if (p >= act.start && (isLast ? p <= act.end : p < act.end)) {
      return act;
    }
  }
  return LANDING_ACT_RANGES[0];
}

export interface CameraPreset {
  readonly active: boolean;
  readonly sceneId: SceneId | null;
  readonly position: readonly [number, number, number];
  readonly target: readonly [number, number, number];
  readonly fov: number;
  readonly scrollScrubbed: boolean;
  readonly interactivePointer: boolean;
}

export const PARKED_PRESET: CameraPreset = {
  active: false,
  sceneId: null,
  position: [0, 3.0, 9.5],
  target: [0, 0.6, 0],
  fov: 42,
  scrollScrubbed: false,
  interactivePointer: false,
};

export const STAGE_LAB_PRESET: CameraPreset = {
  active: true,
  sceneId: "shelf-demo",
  position: [-3.8, 2.8, 9.6],
  target: [-1.2, 0.5, 0],
  fov: 42,
  scrollScrubbed: true,
  interactivePointer: true,
};

export const LANDING_PRESET: CameraPreset = {
  active: true,
  sceneId: "landing-story",
  position: [-4.4, 3.0, 10.2],
  target: [-0.8, 0.7, 0],
  fov: 42,
  scrollScrubbed: true,
  interactivePointer: true,
};

export const STORE_TWIN_PRESET: CameraPreset = {
  active: true,
  sceneId: "store-twin",
  position: [0, 3.4, 14.5],
  target: [0, 0.2, -3.5],
  fov: 44,
  scrollScrubbed: false,
  interactivePointer: true,
};

export function resolveRoutePreset(pathname: string): CameraPreset {
  if (pathname === "/") {
    return LANDING_PRESET;
  }
  if (pathname === "/stage-lab" || pathname.startsWith("/stage-lab/")) {
    return STAGE_LAB_PRESET;
  }
  if (pathname.startsWith("/stores/") && pathname.endsWith("/twin")) {
    return STORE_TWIN_PRESET;
  }
  return PARKED_PRESET;
}

/** Lenis smooth scroll is enabled ONLY on routes that explicitly opt in. */
export function isMotionRouteOptedIn(pathname: string): boolean {
  return resolveRoutePreset(pathname).scrollScrubbed;
}
