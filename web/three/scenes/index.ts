"use client";

/**
 * Dynamic scene registry mapping route scene IDs to lazy-loaded R3F scenes.
 */
import dynamic from "next/dynamic";
import type { ComponentType } from "react";
import type { SceneId } from "@/three/cameraPresets";
import type { QualityTier } from "@/three/quality";

export interface RegisteredSceneProps {
  tier: QualityTier;
  progressRef: { current: number };
  interactivePointer: boolean;
}

const StageLabSceneDynamic = dynamic<RegisteredSceneProps>(
  () => import("@/three/scenes/StageLabScene").then((m) => m.StageLabScene),
  { ssr: false },
);

const LandingSceneDynamic = dynamic<RegisteredSceneProps>(
  () => import("@/three/scenes/LandingScene").then((m) => m.LandingScene),
  { ssr: false },
);

const StoreTwinDynamic = dynamic<RegisteredSceneProps>(
  () => import("@/three/scenes/StoreTwin").then((m) => m.StoreTwin),
  { ssr: false },
);

export const SCENE_REGISTRY: Record<
  SceneId,
  ComponentType<RegisteredSceneProps>
> = {
  "shelf-demo": StageLabSceneDynamic,
  "landing-story": LandingSceneDynamic,
  "store-twin": StoreTwinDynamic,
};
