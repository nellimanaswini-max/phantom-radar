"use client";

/**
 * StoreTwin — instanced 3D shelf wall for `/stores/[id]/twin`.
 *
 * Reuses Prompt 16's single `ShelfInstances` mesh:
 *  - Confirmed stock (`state == 0`) renders in solid clay
 *  - Suspected / phantom SKUs (`state >= 1`) render as score-weighted dotted outlines + shadow
 *  - Top-20 flagged SKUs pulse gently via GPU uniforms driven on the single GSAP ticker
 *  - Hover updates `aHover` in place and emits `emitTwinHoverIndex`
 *  - Click/tap emits `emitTwinSelectIndex` cleanly
 */
import { useThree } from "@react-three/fiber";
import gsap from "gsap";
import dynamic from "next/dynamic";
import { useEffect, useMemo, useRef, useState } from "react";
import { BoxGeometry, MeshStandardMaterial } from "three";
import { resolveCssVarRgbFloat } from "@/lib/tokens";
import {
  emitTwinHoverIndex,
  emitTwinSelectIndex,
  getTwinSceneInput,
  subscribeTwinSceneInput,
  type TwinSceneInput,
} from "@/lib/twinBridge";
import { type ShelfInstanceItem, ShelfInstances } from "@/three/ShelfInstances";
import type { RegisteredSceneProps } from "@/three/scenes";

const HighPostprocessing = dynamic(
  () =>
    import("@/three/scenes/HighPostprocessing").then(
      (m) => m.HighPostprocessing,
    ),
  { ssr: false },
);

const EMPTY_ITEMS: readonly ShelfInstanceItem[] = [];

export function StoreTwin({ tier, interactivePointer }: RegisteredSceneProps) {
  const invalidate = useThree((s) => s.invalidate);
  const [sceneInput, setSceneInput] = useState<TwinSceneInput | null>(() =>
    getTwinSceneInput(),
  );
  const fixedProgressRef = useRef(0.95);

  useEffect(() => {
    return subscribeTwinSceneInput((next) => {
      setSceneInput(next);
      invalidate();
    });
  }, [invalidate]);

  // Single GSAP ticker invalidation (~20 Hz) for Top-20 gentle pulse while active & not reduced-motion
  useEffect(() => {
    if (tier === "static") return;
    const reduced =
      typeof window !== "undefined" &&
      typeof window.matchMedia === "function" &&
      window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    if (reduced) return;

    let lastTick = 0;
    const onTick = (timeSeconds: number) => {
      if (document.hidden) return;
      if (timeSeconds - lastTick >= 0.05) {
        lastTick = timeSeconds;
        invalidate();
      }
    };
    gsap.ticker.add(onTick);
    return () => {
      gsap.ticker.remove(onTick);
    };
  }, [invalidate, tier]);

  // Shared shelf planks spanning up to ~17 aisle bays (for <= 1200 SKUs cleanly)
  const plankGeo = useMemo(() => new BoxGeometry(13.5, 0.07, 1.35), []);
  const plankMaterial = useMemo(() => {
    const [r, g, b] = resolveCssVarRgbFloat("--pr-neutral-200");
    const mat = new MeshStandardMaterial({ roughness: 0.9, metalness: 0 });
    mat.color.setRGB(r, g, b);
    return mat;
  }, []);

  useEffect(() => {
    return () => {
      plankGeo.dispose();
      plankMaterial.dispose();
    };
  }, [plankGeo, plankMaterial]);

  const shelfYs = [-2.18, -1.03, 0.12, 1.27];
  const instanceItems = sceneInput?.instanceItems ?? EMPTY_ITEMS;
  const cols = Math.min(
    12,
    Math.max(4, Math.ceil(Math.sqrt(Math.max(1, instanceItems.length) * 1.5))),
  );
  const bayCount = Math.max(1, Math.ceil(instanceItems.length / (cols * 4)));
  const aisleZs = Array.from({ length: bayCount }, (_, b) => -b * 1.35);

  return (
    <group>
      <ambientLight intensity={1.15} />
      <directionalLight position={[6, 9, 8]} intensity={0.9} />

      {aisleZs.map((z) =>
        shelfYs.map((y, idx) => (
          <mesh
            key={`${z}-${idx}`}
            geometry={plankGeo}
            material={plankMaterial}
            position={[0, y, z]}
          />
        )),
      )}

      <ShelfInstances
        items={instanceItems}
        tier={tier}
        progressRef={fixedProgressRef}
        interactivePointer={interactivePointer}
        outlineAllSuspected
        pulseTop20
        selectedIndex={sceneInput?.selectedIndex ?? null}
        onHoverIndex={emitTwinHoverIndex}
        onSelectIndex={emitTwinSelectIndex}
      />

      {tier === "high" && <HighPostprocessing />}
    </group>
  );
}
