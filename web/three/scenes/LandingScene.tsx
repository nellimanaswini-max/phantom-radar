"use client";

/**
 * LandingScene — 3D shelf stage for the 9-act landing story (`/`).
 *
 * Uses strictly deterministic seeded synthetic shelf items (zero DataProvider or
 * `local` data access). Hovering (desktop) or tapping (mobile) any box lifts
 * it in the vertex shader and publishes a synthetic retail price-tag card via
 * `publishSyntheticBoxSelection`.
 */
import { useFrame, useThree } from "@react-three/fiber";
import dynamic from "next/dynamic";
import { useEffect, useMemo, useRef } from "react";
import { BoxGeometry, MeshStandardMaterial, Vector3 } from "three";
import {
  publishSyntheticBoxSelection,
  resolveSyntheticBoxTag,
} from "@/lib/landingInspect";
import { resolveCssVarRgbFloat } from "@/lib/tokens";
import { isBoundsInCameraFrustum } from "@/three/frustum";
import { TIER_BUDGETS } from "@/three/quality";
import {
  type ShelfBoxState,
  type ShelfInstanceItem,
  ShelfInstances,
} from "@/three/ShelfInstances";
import type { RegisteredSceneProps } from "@/three/scenes";

const HighPostprocessing = dynamic(
  () =>
    import("@/three/scenes/HighPostprocessing").then(
      (m) => m.HighPostprocessing,
    ),
  { ssr: false },
);

function buildLandingShelfItems(count: number): ShelfInstanceItem[] {
  const items: ShelfInstanceItem[] = [];
  for (let i = 0; i < count; i += 1) {
    // Rich visual contrast for hero dissolve (~22% phantom, ~14% misplaced, ~8% delisted)
    const mod = (i * 19 + 5) % 100;
    const state: ShelfBoxState = mod < 22 ? 1 : mod < 36 ? 2 : mod < 44 ? 3 : 0;
    const score = ((i * 31 + 13) % 100) / 100;
    const seed = ((i * 47 + 11) % 1000) / 1000;
    items.push({ state, score, seed });
  }
  return items;
}

export function LandingScene({
  tier,
  progressRef,
  interactivePointer,
}: RegisteredSceneProps) {
  const { camera } = useThree();
  const visibleRef = useRef(true);
  const minBound = useMemo(() => new Vector3(-9, -4, -12), []);
  const maxBound = useMemo(() => new Vector3(9, 4, 4), []);

  const targetCount = Math.min(200, TIER_BUDGETS[tier].maxInstances);
  const items = useMemo(
    () => buildLandingShelfItems(targetCount),
    [targetCount],
  );

  // Shared shelf planks created once and disposed on unmount
  const railGeo = useMemo(() => new BoxGeometry(14.5, 0.08, 1.45), []);
  const railMaterial = useMemo(() => {
    const [r, g, b] = resolveCssVarRgbFloat("--pr-neutral-200");
    const mat = new MeshStandardMaterial({ roughness: 0.9, metalness: 0 });
    mat.color.setRGB(r, g, b);
    return mat;
  }, []);

  useEffect(() => {
    return () => {
      railGeo.dispose();
      railMaterial.dispose();
    };
  }, [railGeo, railMaterial]);

  useFrame(() => {
    visibleRef.current = isBoundsInCameraFrustum(camera, minBound, maxBound);
  });

  const shelfYs = [-2.18, -1.03, 0.12, 1.27];

  return (
    <group>
      <ambientLight intensity={1.18} />
      <directionalLight position={[5, 8, 6]} intensity={0.92} />

      {shelfYs.map((y, idx) => (
        <mesh
          key={idx}
          geometry={railGeo}
          material={railMaterial}
          position={[0, y, -1.35]}
        />
      ))}

      <ShelfInstances
        items={items}
        tier={tier}
        progressRef={progressRef}
        interactivePointer={interactivePointer}
        onSelectIndex={(idx) => {
          if (idx === null || idx < 0 || idx >= items.length) {
            publishSyntheticBoxSelection(null);
            return;
          }
          publishSyntheticBoxSelection(
            resolveSyntheticBoxTag(idx, items[idx].state),
          );
        }}
      />

      {tier === "high" && <HighPostprocessing />}
    </group>
  );
}
