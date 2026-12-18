"use client";

/**
 * StageCanvas — the single persistent R3F <Canvas> mounted once in RootLayout.
 *
 * Implements:
 *  - Quiet mode (`frameloop="never"`, hidden wrapper) on routes with `preset.active === false`
 *  - Demand render gating (`frameloop="demand"`) calling `invalidate()` only while
 *    camera damping, scroll progress, or pointer movement is settling
 *  - Pause on `document.hidden` and off-screen (`IntersectionObserver`)
 *  - WebGL context lost / restored recovery + fallback signal
 *  - Live FrameBudgetMonitor auto-downgrading tiers on slow frames
 *  - Debug telemetry ref (`calls`, `triangles`, `frameTimeMs`, `frameCount`, `isIdle`)
 */
import { Canvas, type RootState, useFrame, useThree } from "@react-three/fiber";
import { Suspense, useEffect, useMemo, useRef, useState } from "react";
import { MathUtils, PerspectiveCamera, Vector3 } from "three";
import { getTwinCameraFocus } from "@/lib/twinBridge";
import { resolveCssVarRgbFloat } from "@/lib/tokens";
import type { CameraPreset } from "@/three/cameraPresets";
import {
  createCameraRail,
  createLandingCameraRail,
  sampleCameraRail,
} from "@/three/cameraRail";
import {
  FrameBudgetMonitor,
  type QualityTier,
  TIER_BUDGETS,
} from "@/three/quality";
import { SCENE_REGISTRY } from "@/three/scenes";

export interface StageTelemetry {
  frameCount: number;
  lastFrameMs: number;
  avgFrameMs: number;
  drawCalls: number;
  triangles: number;
  isIdle: boolean;
  contextLost: boolean;
}

interface StageCanvasProps {
  preset: CameraPreset;
  tier: QualityTier;
  contextLost: boolean;
  progressRef: { current: number };
  telemetryRef: { current: StageTelemetry };
  invalidateBusRef: { current: (() => void) | null };
  onDowngradeTier: () => void;
  onContextLostChange: (lost: boolean) => void;
}

interface CameraRigProps {
  preset: CameraPreset;
  progressRef: { current: number };
  telemetryRef: { current: StageTelemetry };
  invalidateBusRef: { current: (() => void) | null };
  monitor: FrameBudgetMonitor;
  onDowngradeTier: () => void;
}

function stepCameraRig(
  frameState: RootState,
  delta: number,
  preset: CameraPreset,
  rail: ReturnType<typeof createCameraRail>,
  progress: number,
  desiredPos: Vector3,
  desiredTarget: Vector3,
  currentTarget: Vector3,
  telemetry: StageTelemetry,
  prevTickTime: { current: number },
  monitor: FrameBudgetMonitor,
  onDowngradeTier: () => void,
): void {
  if (!preset.active) {
    telemetry.isIdle = true;
    return;
  }

  const now = performance.now();
  const dtMs =
    prevTickTime.current > 0 ? now - prevTickTime.current : delta * 1000;
  prevTickTime.current = now;

  if (monitor.recordFrame(dtMs)) {
    onDowngradeTier();
  }

  if (preset.scrollScrubbed) {
    sampleCameraRail(rail, progress, desiredPos, desiredTarget);
  } else {
    const focusOverride =
      preset.sceneId === "store-twin" ? getTwinCameraFocus() : null;
    if (focusOverride) {
      desiredPos.set(...focusOverride.position);
      desiredTarget.set(...focusOverride.target);
    } else {
      desiredPos.set(...preset.position);
      desiredTarget.set(...preset.target);
    }
  }

  const step = Math.min(0.1, Math.max(0.008, delta));
  const lambda = 7.5;
  const { camera, gl, invalidate } = frameState;

  camera.position.x = MathUtils.damp(
    camera.position.x,
    desiredPos.x,
    lambda,
    step,
  );
  camera.position.y = MathUtils.damp(
    camera.position.y,
    desiredPos.y,
    lambda,
    step,
  );
  camera.position.z = MathUtils.damp(
    camera.position.z,
    desiredPos.z,
    lambda,
    step,
  );

  currentTarget.x = MathUtils.damp(
    currentTarget.x,
    desiredTarget.x,
    lambda,
    step,
  );
  currentTarget.y = MathUtils.damp(
    currentTarget.y,
    desiredTarget.y,
    lambda,
    step,
  );
  currentTarget.z = MathUtils.damp(
    currentTarget.z,
    desiredTarget.z,
    lambda,
    step,
  );

  camera.lookAt(currentTarget);

  if (
    camera instanceof PerspectiveCamera &&
    Math.abs(camera.fov - preset.fov) > 0.05
  ) {
    camera.fov = MathUtils.damp(camera.fov, preset.fov, lambda, step);
    camera.updateProjectionMatrix();
  }

  const posDiff = camera.position.distanceTo(desiredPos);
  const targetDiff = currentTarget.distanceTo(desiredTarget);

  telemetry.frameCount += 1;
  telemetry.lastFrameMs = Number(dtMs.toFixed(2));
  telemetry.drawCalls = gl.info.render.calls;
  telemetry.triangles = gl.info.render.triangles;

  if (posDiff > 0.002 || targetDiff > 0.002) {
    telemetry.isIdle = false;
    invalidate();
  } else {
    telemetry.isIdle = true;
  }
}

function CameraRig({
  preset,
  progressRef,
  telemetryRef,
  invalidateBusRef,
  monitor,
  onDowngradeTier,
}: CameraRigProps) {
  const invalidate = useThree((state) => state.invalidate);
  const labRail = useMemo(() => createCameraRail(), []);
  const landingRail = useMemo(() => createLandingCameraRail(), []);
  const activeRail = preset.sceneId === "landing-story" ? landingRail : labRail;

  // Reusable refs — zero per-frame allocations
  const desiredPos = useRef(new Vector3(...preset.position));
  const desiredTarget = useRef(new Vector3(...preset.target));
  const currentTarget = useRef(new Vector3(...preset.target));
  const prevTickTime = useRef<number>(0);

  useEffect(() => {
    invalidateBusRef.current = () => {
      telemetryRef.current.isIdle = false;
      invalidate();
    };
    return () => {
      invalidateBusRef.current = null;
    };
  }, [invalidate, invalidateBusRef, telemetryRef]);

  // Kick one frame whenever preset changes
  useEffect(() => {
    if (preset.active) {
      telemetryRef.current.isIdle = false;
      invalidate();
    }
  }, [invalidate, preset, telemetryRef]);

  useFrame((frameState, delta) => {
    stepCameraRig(
      frameState,
      delta,
      preset,
      activeRail,
      progressRef.current,
      desiredPos.current,
      desiredTarget.current,
      currentTarget.current,
      telemetryRef.current,
      prevTickTime,
      monitor,
      onDowngradeTier,
    );
  });

  return null;
}

export function StageCanvas({
  preset,
  tier,
  contextLost,
  progressRef,
  telemetryRef,
  invalidateBusRef,
  onDowngradeTier,
  onContextLostChange,
}: StageCanvasProps) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const [pageHidden, setPageHidden] = useState(false);
  const [inViewport, setInViewport] = useState(true);
  const monitor = useMemo(() => new FrameBudgetMonitor(15, 36), []);

  useEffect(() => {
    const onVis = () => setPageHidden(document.hidden);
    document.addEventListener("visibilitychange", onVis);
    return () => document.removeEventListener("visibilitychange", onVis);
  }, []);

  useEffect(() => {
    const el = containerRef.current;
    if (!el || typeof IntersectionObserver === "undefined") return;
    const obs = new IntersectionObserver(
      (entries) => {
        const entry = entries[0];
        if (entry) setInViewport(entry.isIntersecting);
      },
      { threshold: 0.01 },
    );
    obs.observe(el);
    return () => obs.disconnect();
  }, []);

  const budget = TIER_BUDGETS[tier];
  const shouldRender =
    preset.active &&
    tier !== "static" &&
    !pageHidden &&
    inViewport &&
    !contextLost;

  const ActiveScene = preset.sceneId ? SCENE_REGISTRY[preset.sceneId] : null;
  const [bgR, bgG, bgB] = useMemo(
    () => resolveCssVarRgbFloat("--pr-surface-page"),
    [],
  );

  return (
    <div
      ref={containerRef}
      data-testid="persistent-stage-wrapper"
      data-stage-active={String(preset.active)}
      data-stage-tier={tier}
      aria-hidden="true"
      className={[
        "fixed inset-0 z-0 transition-opacity duration-200",
        preset.active
          ? "opacity-100"
          : "pointer-events-none opacity-0 invisible",
        preset.active && preset.interactivePointer
          ? "pointer-events-auto"
          : "pointer-events-none",
      ].join(" ")}
    >
      <Canvas
        frameloop={shouldRender ? "demand" : "never"}
        dpr={[1, budget.dprCap]}
        camera={{
          position: [...preset.position],
          fov: preset.fov,
          near: 0.1,
          far: 80,
        }}
        gl={{
          antialias: tier !== "low",
          alpha: true,
          powerPreference: "high-performance",
        }}
        onCreated={({ gl, scene }) => {
          scene.background = null;
          gl.setClearColor(
            (Math.round(bgR * 255) << 16) |
              (Math.round(bgG * 255) << 8) |
              Math.round(bgB * 255),
            0,
          );
          const canvasEl = gl.domElement;
          canvasEl.setAttribute("data-testid", "persistent-stage-canvas");

          const onLost = (ev: Event) => {
            ev.preventDefault();
            telemetryRef.current.contextLost = true;
            onContextLostChange(true);
          };
          const onRestored = () => {
            telemetryRef.current.contextLost = false;
            onContextLostChange(false);
            invalidateBusRef.current?.();
          };
          canvasEl.addEventListener("webglcontextlost", onLost);
          canvasEl.addEventListener("webglcontextrestored", onRestored);
        }}
      >
        <CameraRig
          preset={preset}
          progressRef={progressRef}
          telemetryRef={telemetryRef}
          invalidateBusRef={invalidateBusRef}
          monitor={monitor}
          onDowngradeTier={onDowngradeTier}
        />

        {ActiveScene && preset.active && (
          <Suspense fallback={null}>
            <ActiveScene
              tier={tier}
              progressRef={progressRef}
              interactivePointer={preset.interactivePointer}
            />
          </Suspense>
        )}
      </Canvas>
    </div>
  );
}
