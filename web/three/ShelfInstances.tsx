"use client";

/**
 * ShelfInstances — single InstancedMesh shelf carton renderer.
 *
 * Strictly decoupled from DataProvider: accepts plain `{ state, score, seed }`
 * typed items from a parent scene. Stores per-instance attributes in
 * InstancedBufferAttributes updated in place when items change, animates in GLSL
 * via uniforms (`uTime`, `uProgress`), and throttles hover raycast picking to <= 30 Hz.
 */
import { type ThreeEvent, useFrame, useThree } from "@react-three/fiber";
import { useEffect, useRef } from "react";
import {
  BoxGeometry,
  InstancedBufferAttribute,
  type InstancedMesh,
  Object3D,
  PlaneGeometry,
} from "three";
import { resolveCssVarRgbFloat } from "@/lib/tokens";
import {
  createContactShadowMaterial,
  createDottedOutlineMaterial,
  createPhantomDissolveMaterial,
} from "@/three/materials";
import type { QualityTier } from "@/three/quality";
import { TIER_BUDGETS } from "@/three/quality";

/** 0 = normal, 1 = phantom, 2 = misplaced, 3 = delisted */
export type ShelfBoxState = 0 | 1 | 2 | 3;

export interface ShelfInstanceItem {
  readonly state: ShelfBoxState;
  readonly score: number;
  readonly seed: number;
  readonly isTopFlagged?: boolean;
}

interface ShelfInstancesProps {
  items: readonly ShelfInstanceItem[];
  tier: QualityTier;
  progressRef: { current: number };
  interactivePointer?: boolean;
  outlineAllSuspected?: boolean;
  pulseTop20?: boolean;
  selectedIndex?: number | null;
  onHoverIndex?: (index: number | null) => void;
  onSelectIndex?: (index: number | null) => void;
}

interface ShelfGpuResources {
  boxGeo: BoxGeometry;
  outlineGeo: BoxGeometry;
  shadowGeo: PlaneGeometry;
  boxMaterial: ReturnType<typeof createPhantomDissolveMaterial>;
  outlineMaterial: ReturnType<typeof createDottedOutlineMaterial>;
  shadowMaterial: ReturnType<typeof createContactShadowMaterial>;
  attrArrays: {
    state: Float32Array;
    score: Float32Array;
    hover: Float32Array;
    seed: Float32Array;
    color: Float32Array;
  };
}

const PICK_MIN_INTERVAL_MS = 34; // <= 30 Hz throttled hover picking

function stateToTokenVar(state: ShelfBoxState): string {
  switch (state) {
    case 1:
      return "--pr-signal-phantom-fg";
    case 2:
      return "--pr-signal-misplaced-fg";
    case 3:
      return "--pr-signal-delisted-fg";
    default:
      return "--pr-neutral-300";
  }
}

export function ShelfInstances({
  items,
  tier,
  progressRef,
  interactivePointer = true,
  outlineAllSuspected = false,
  pulseTop20 = false,
  selectedIndex = null,
  onHoverIndex,
  onSelectIndex,
}: ShelfInstancesProps) {
  const invalidate = useThree((state) => state.invalidate);
  const boxMeshRef = useRef<InstancedMesh | null>(null);
  const outlineMeshRef = useRef<InstancedMesh | null>(null);
  const shadowMeshRef = useRef<InstancedMesh | null>(null);
  const resourcesRef = useRef<ShelfGpuResources | null>(null);

  const hoveredIdxRef = useRef<number>(-1);
  const lastPickTimeRef = useRef<number>(0);

  const maxInstances = TIER_BUDGETS[tier].maxInstances;
  const maxCapacity = Math.max(1, maxInstances);
  const count = Math.min(items.length, maxInstances);

  // Allocate shared geometries, shader materials, and typed arrays imperatively in ref
  useEffect(() => {
    const boxMesh = boxMeshRef.current;
    const outlineMesh = outlineMeshRef.current;
    const shadowMesh = shadowMeshRef.current;
    if (!boxMesh || !outlineMesh || !shadowMesh) return;

    const boxGeo = new BoxGeometry(0.68, 0.78, 0.56);
    const outlineGeo = new BoxGeometry(0.68, 0.78, 0.56);
    const shadowGeo = new PlaneGeometry(1.05, 0.92);
    shadowGeo.rotateX(-Math.PI / 2);

    const boxMaterial = createPhantomDissolveMaterial();
    const outlineMaterial = createDottedOutlineMaterial();
    const shadowMaterial = createContactShadowMaterial();

    const attrArrays = {
      state: new Float32Array(maxCapacity),
      score: new Float32Array(maxCapacity),
      hover: new Float32Array(maxCapacity),
      seed: new Float32Array(maxCapacity),
      color: new Float32Array(maxCapacity * 3),
    };

    const stateAttr = new InstancedBufferAttribute(attrArrays.state, 1);
    const scoreAttr = new InstancedBufferAttribute(attrArrays.score, 1);
    const hoverAttr = new InstancedBufferAttribute(attrArrays.hover, 1);
    const seedAttr = new InstancedBufferAttribute(attrArrays.seed, 1);
    const colorAttr = new InstancedBufferAttribute(attrArrays.color, 3);

    boxGeo.setAttribute("aState", stateAttr);
    boxGeo.setAttribute("aScore", scoreAttr);
    boxGeo.setAttribute("aHover", hoverAttr);
    boxGeo.setAttribute("aSeed", seedAttr);
    boxGeo.setAttribute("aColor", colorAttr);

    outlineGeo.setAttribute("aState", stateAttr);
    outlineGeo.setAttribute("aScore", scoreAttr);
    outlineGeo.setAttribute("aHover", hoverAttr);
    outlineGeo.setAttribute("aSeed", seedAttr);
    outlineGeo.setAttribute("aColor", colorAttr);

    shadowGeo.setAttribute("aState", stateAttr);
    shadowGeo.setAttribute("aHover", hoverAttr);

    // Replace R3F placeholder geometry/material and dispose placeholders
    const prevBoxGeo = boxMesh.geometry;
    const prevBoxMat = boxMesh.material;
    const prevOutlineGeo = outlineMesh.geometry;
    const prevOutlineMat = outlineMesh.material;
    const prevShadowGeo = shadowMesh.geometry;
    const prevShadowMat = shadowMesh.material;

    boxMesh.geometry = boxGeo;
    boxMesh.material = boxMaterial;
    outlineMesh.geometry = outlineGeo;
    outlineMesh.material = outlineMaterial;
    shadowMesh.geometry = shadowGeo;
    shadowMesh.material = shadowMaterial;

    prevBoxGeo.dispose();
    prevOutlineGeo.dispose();
    prevShadowGeo.dispose();
    if (!Array.isArray(prevBoxMat)) prevBoxMat.dispose();
    if (!Array.isArray(prevOutlineMat)) prevOutlineMat.dispose();
    if (!Array.isArray(prevShadowMat)) prevShadowMat.dispose();

    resourcesRef.current = {
      boxGeo,
      outlineGeo,
      shadowGeo,
      boxMaterial,
      outlineMaterial,
      shadowMaterial,
      attrArrays,
    };

    return () => {
      resourcesRef.current = null;
      boxGeo.dispose();
      outlineGeo.dispose();
      shadowGeo.dispose();
      boxMaterial.dispose();
      outlineMaterial.dispose();
      shadowMaterial.dispose();
    };
  }, [maxCapacity]);

  // Populate transforms and per-instance attributes when items/count change
  useEffect(() => {
    const boxMesh = boxMeshRef.current;
    const outlineMesh = outlineMeshRef.current;
    const shadowMesh = shadowMeshRef.current;
    const res = resourcesRef.current;
    if (!boxMesh || !outlineMesh || !shadowMesh || !res || count === 0) {
      return;
    }

    const dummy = new Object3D();
    const cols = Math.min(12, Math.max(4, Math.ceil(Math.sqrt(count * 1.5))));
    const shelves = 4;

    for (let i = 0; i < count; i += 1) {
      const item = items[i];
      const col = i % cols;
      const shelf = Math.floor(i / cols) % shelves;
      const aisleDepth = Math.floor(i / (cols * shelves));

      const x = (col - (cols - 1) / 2) * 1.05;
      const y = (shelf - 1.5) * 1.15;
      const z = -aisleDepth * 1.35;

      const scaleY = 0.85 + (item.seed % 0.3);
      dummy.position.set(x, y, z);
      dummy.rotation.set(0, (item.seed - 0.5) * 0.14, 0);
      dummy.scale.set(1, scaleY, 1);
      dummy.updateMatrix();

      boxMesh.setMatrixAt(i, dummy.matrix);
      outlineMesh.setMatrixAt(i, dummy.matrix);

      dummy.position.set(x, y - 0.41 * scaleY, z);
      dummy.rotation.set(0, 0, 0);
      dummy.scale.set(1, 1, 1);
      dummy.updateMatrix();
      shadowMesh.setMatrixAt(i, dummy.matrix);

      res.attrArrays.state[i] = item.state;
      res.attrArrays.score[i] = item.score;
      res.attrArrays.seed[i] = item.seed;
      res.attrArrays.hover[i] =
        i === hoveredIdxRef.current || i === selectedIndex ? 1 : 0;

      const [r, g, b] = resolveCssVarRgbFloat(stateToTokenVar(item.state));
      res.attrArrays.color[i * 3] = r;
      res.attrArrays.color[i * 3 + 1] = g;
      res.attrArrays.color[i * 3 + 2] = b;
    }

    boxMesh.count = count;
    outlineMesh.count = count;
    shadowMesh.count = count;
    boxMesh.instanceMatrix.needsUpdate = true;
    outlineMesh.instanceMatrix.needsUpdate = true;
    shadowMesh.instanceMatrix.needsUpdate = true;

    for (const attrName of ["aState", "aScore", "aHover", "aSeed", "aColor"]) {
      const attr = res.boxGeo.getAttribute(attrName);
      if (attr) attr.needsUpdate = true;
    }
    invalidate();
  }, [count, invalidate, items, maxCapacity, selectedIndex]);

  // Synchronize selectedIndex highlight attribute in place without rebuilding geometries
  useEffect(() => {
    const res = resourcesRef.current;
    if (!res) return;
    for (let i = 0; i < count; i += 1) {
      res.attrArrays.hover[i] =
        i === hoveredIdxRef.current || i === selectedIndex ? 1 : 0;
    }
    const hoverAttr = res.boxGeo.getAttribute("aHover");
    if (hoverAttr) hoverAttr.needsUpdate = true;
    invalidate();
  }, [count, invalidate, selectedIndex]);

  function setHoveredIndex(nextIdx: number): void {
    const res = resourcesRef.current;
    if (!res) return;
    const prevIdx = hoveredIdxRef.current;
    if (prevIdx === nextIdx) return;

    if (prevIdx >= 0 && prevIdx < count) {
      res.attrArrays.hover[prevIdx] = prevIdx === selectedIndex ? 1 : 0;
    }
    if (nextIdx >= 0 && nextIdx < count) {
      res.attrArrays.hover[nextIdx] = 1;
    }
    hoveredIdxRef.current = nextIdx;

    const hoverAttr = res.boxGeo.getAttribute("aHover");
    if (hoverAttr) hoverAttr.needsUpdate = true;
    const hoverCb = onHoverIndex ?? onSelectIndex;
    hoverCb?.(nextIdx >= 0 ? nextIdx : null);
    invalidate();
  }

  function handlePointerMove(e: ThreeEvent<PointerEvent>): void {
    if (!interactivePointer || e.pointerType === "touch") return;
    const now = performance.now();
    if (now - lastPickTimeRef.current < PICK_MIN_INTERVAL_MS) return;
    lastPickTimeRef.current = now;
    e.stopPropagation();
    if (typeof e.instanceId === "number") {
      setHoveredIndex(e.instanceId);
    }
  }

  function handlePointerOut(): void {
    if (hoveredIdxRef.current !== -1) {
      setHoveredIndex(-1);
    }
  }

  function handleClick(e: ThreeEvent<MouseEvent>): void {
    if (!interactivePointer) return;
    e.stopPropagation();
    if (typeof e.instanceId === "number") {
      setHoveredIndex(e.instanceId);
      onSelectIndex?.(e.instanceId);
    }
  }

  // Uniform updates ONLY (zero per-instance CPU work, zero allocations)
  useFrame((state) => {
    const res = resourcesRef.current;
    if (!res) return;
    const p = progressRef.current;
    const t = state.clock.elapsedTime;
    const pulse = pulseTop20 ? 1 : 0;
    const outlineMode = outlineAllSuspected ? 1 : 0;

    res.boxMaterial.uniforms.uTime.value = t;
    res.boxMaterial.uniforms.uProgress.value = p;
    res.boxMaterial.uniforms.uPulseStrength.value = pulse;
    res.boxMaterial.uniforms.uOutlineAllSuspected.value = outlineMode;

    res.outlineMaterial.uniforms.uTime.value = t;
    res.outlineMaterial.uniforms.uProgress.value = p;
    res.outlineMaterial.uniforms.uPulseStrength.value = pulse;
    res.outlineMaterial.uniforms.uOutlineAllSuspected.value = outlineMode;

    res.shadowMaterial.uniforms.uProgress.value = p;
    res.shadowMaterial.uniforms.uOutlineAllSuspected.value = outlineMode;
  });

  if (count === 0) return null;

  return (
    <group>
      <instancedMesh
        ref={shadowMeshRef}
        args={[undefined, undefined, maxCapacity]}
        frustumCulled={false}
      />
      <instancedMesh
        ref={outlineMeshRef}
        args={[undefined, undefined, maxCapacity]}
        frustumCulled={false}
      />
      <instancedMesh
        ref={boxMeshRef}
        args={[undefined, undefined, maxCapacity]}
        frustumCulled={false}
        onPointerMove={handlePointerMove}
        onPointerOut={handlePointerOut}
        onClick={handleClick}
      />
    </group>
  );
}
