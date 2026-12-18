"use client";

/**
 * StageLabScene — synthetic demo retail shelf bay for `/stage-lab`.
 *
 * Uses pure deterministic seeded items (`ShelfInstanceItem`) without importing
 * DataProvider. Dynamically loads HighPostprocessing only on `high` tier.
 */
import { useFrame, useThree } from "@react-three/fiber";
import dynamic from "next/dynamic";
import { useEffect, useMemo, useRef } from "react";
import { BoxGeometry, MeshStandardMaterial, Vector3 } from "three";
import { resolveCssVarRgbFloat } from "@/lib/tokens";
import { isBoundsInCameraFrustum } from "@/three/frustum";
import { TIER_BUDGETS, type QualityTier } from "@/three/quality";
import {
  type ShelfBoxState,
  type ShelfInstanceItem,
  ShelfInstances,
} from "@/three/ShelfInstances";

const HighPostprocessing = dynamic(
  () =>
    import("@/three/scenes/HighPostprocessing").then(
      (m) => m.HighPostprocessing,
    ),
  { ssr: false },
);

function generateSyntheticShelfItems(count: number): ShelfInstanceItem[] {
  const items: ShelfInstanceItem[] = [];
  for (let i = 0; i < count; i += 1) {
    // Deterministic seeded distribution: ~18% phantom, ~12% misplaced, ~6% delisted
    const mod = (i * 17 + 3) % 100;
    const state: ShelfBoxState = mod < 18 ? 1 : mod < 30 ? 2 : mod < 36 ? 3 : 0;
    const score = ((i * 29 + 11) % 100) / 100;
    const seed = ((i * 53 + 7) % 1000) / 1000;
    items.push({ state, score, seed });
  }
  return items;
}

export interface StageSceneProps {
  tier: QualityTier;
  progressRef: { current: number };
  interactivePointer: boolean;
}

export function StageLabScene({
  tier,
  progressRef,
  interactivePointer,
}: StageSceneProps) {
  const { camera } = useThree();
  const visibleRef = useRef(true);
  const minBound = useMemo(() => new Vector3(-8, -4, -12), []);
  const maxBound = useMemo(() => new Vector3(8, 4, 4), []);

  const targetCount = Math.min(180, TIER_BUDGETS[tier].maxInstances);
  const items = useMemo(
    () => generateSyntheticShelfItems(targetCount),
    [targetCount],
  );

  // Shared shelf plank geometry & material disposed cleanly on unmount
  const railGeo = useMemo(() => new BoxGeometry(13.5, 0.08, 1.4), []);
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
      <ambientLight intensity={1.15} />
      <directionalLight position={[5, 8, 6]} intensity={0.9} />

      {shelfYs.map((y) => (
        <mesh
          key={y}
          geometry={railGeo}
          material={railMaterial}
          position={[0, y, 0]}
        />
      ))}

      <ShelfInstances
        items={items}
        tier={tier}
        progressRef={progressRef}
        interactivePointer={interactivePointer}
      />

      {TIER_BUDGETS[tier].postprocessing && <HighPostprocessing />}
    </group>
  );
}
