"use client";

/**
 * Stage — persistent 3D engine coordinator mounted once in RootLayout.
 *
 * Responsibilities:
 *  - Resolves route preset & Quiet Mode (`active === false` parks the canvas)
 *  - Initializes Lenis + GSAP ticker only on opted-in routes (`initRouteMotion`)
 *  - Dynamically imports `StageCanvas` only after visiting a non-static 3D route
 *  - Keeps the SAME `<canvas>` DOM element alive across route transitions
 *  - Renders no `<canvas>` in `static` tier or when WebGL context is unavailable
 *  - Provides `D`-key hidden debug overlay + `window.__PR_STAGE_DEBUG__` test hook
 */
import dynamic from "next/dynamic";
import { usePathname } from "next/navigation";
import {
  createContext,
  type ReactNode,
  Suspense,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
} from "react";
import {
  initRouteMotion,
  scrollProgressRef,
  subscribeScrollProgress,
} from "@/lib/motion";
import {
  getActForProgress,
  getLandingActForProgress,
  isMotionRouteOptedIn,
  resolveRoutePreset,
} from "@/three/cameraPresets";
import {
  detectHardwareHints,
  downgradeTier,
  type QualityTier,
  selectInitialTier,
  TIER_BUDGETS,
} from "@/three/quality";
import type { StageTelemetry } from "@/three/StageCanvas";

const StageCanvasDynamic = dynamic(
  () => import("@/three/StageCanvas").then((m) => m.StageCanvas),
  { ssr: false },
);

interface StageContextValue {
  readonly tier: QualityTier;
  readonly setTier: (next: QualityTier) => void;
  readonly active: boolean;
  readonly contextLost: boolean;
  readonly forceStaticFallback: boolean;
  readonly invalidateStage: () => void;
}

const StageContext = createContext<StageContextValue>({
  tier: "high",
  setTier: () => {},
  active: false,
  contextLost: false,
  forceStaticFallback: false,
  invalidateStage: () => {},
});

export function useStageStatus(): StageContextValue {
  return useContext(StageContext);
}

declare global {
  interface Window {
    __PR_STAGE_DEBUG__?: {
      getState: () => {
        tier: QualityTier;
        active: boolean;
        frameCount: number;
        lastFrameMs: number;
        drawCalls: number;
        triangles: number;
        isIdle: boolean;
        contextLost: boolean;
        actId: string;
        progress: number;
      };
      setTier: (next: QualityTier) => void;
      simulateSlowFrames: () => QualityTier;
      invalidate: () => void;
    };
  }
}

function StagePathnameSync({
  onPathnameChange,
}: {
  onPathnameChange: (pathname: string) => void;
}) {
  const pathname = usePathname() ?? "/";
  useEffect(() => {
    onPathnameChange(pathname);
  }, [onPathnameChange, pathname]);
  return null;
}

export function Stage({ children }: { children: ReactNode }) {
  const [pathname, setPathname] = useState<string>("/");
  const preset = useMemo(() => resolveRoutePreset(pathname), [pathname]);
  const motionOptedIn = useMemo(
    () => isMotionRouteOptedIn(pathname),
    [pathname],
  );

  const [tier, setTier] = useState<QualityTier>("high");
  const tierRef = useRef<QualityTier>("high");
  const tierInitializedRef = useRef<boolean>(false);
  const [hasActivated3D, setHasActivated3D] = useState(false);
  const [contextLost, setContextLost] = useState(false);
  const [debugOpen, setDebugOpen] = useState(false);
  const [debugSnapshot, setDebugSnapshot] = useState<StageTelemetry>({
    frameCount: 0,
    lastFrameMs: 0,
    avgFrameMs: 0,
    drawCalls: 0,
    triangles: 0,
    isIdle: true,
    contextLost: false,
  });

  const telemetryRef = useRef<StageTelemetry>({
    frameCount: 0,
    lastFrameMs: 0,
    avgFrameMs: 0,
    drawCalls: 0,
    triangles: 0,
    isIdle: true,
    contextLost: false,
  });
  const invalidateBusRef = useRef<(() => void) | null>(null);

  const applyTier = useCallback((next: QualityTier) => {
    tierInitializedRef.current = true;
    tierRef.current = next;
    setTier(next);
  }, []);

  // Detect initial tier & latch 3D activation on client mount without synchronous setState in effect
  useEffect(() => {
    const raf = requestAnimationFrame(() => {
      let resolved = tierRef.current;
      if (!tierInitializedRef.current) {
        const hints = detectHardwareHints();
        resolved = selectInitialTier(hints);
        applyTier(resolved);
      }
      if (preset.active && resolved !== "static") {
        setHasActivated3D(true);
      }
    });
    return () => cancelAnimationFrame(raf);
  }, [applyTier, preset.active]);

  // Lenis + GSAP ticker active ONLY on opted-in routes
  useEffect(() => {
    const handle = initRouteMotion(motionOptedIn);
    const unsubscribe = subscribeScrollProgress(() => {
      if (preset.active) {
        invalidateBusRef.current?.();
      }
    });
    return () => {
      unsubscribe();
      handle.destroy();
    };
  }, [motionOptedIn, preset.active]);

  const handleDowngradeTier = useCallback(() => {
    const downgraded = downgradeTier(tierRef.current);
    applyTier(downgraded);
  }, [applyTier]);

  // Keyboard toggle (`D`) for hidden 3D telemetry panel
  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if (
        e.key.toLowerCase() === "d" &&
        !e.metaKey &&
        !e.ctrlKey &&
        !e.altKey &&
        !(e.target instanceof HTMLInputElement) &&
        !(e.target instanceof HTMLTextAreaElement)
      ) {
        setDebugOpen((prev) => !prev);
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, []);

  // Refresh debug overlay metrics ONLY while panel is open (zero per-frame React overhead otherwise)
  useEffect(() => {
    if (!debugOpen) return;
    const id = setInterval(() => {
      setDebugSnapshot({ ...telemetryRef.current });
    }, 250);
    return () => clearInterval(id);
  }, [debugOpen]);

  // Expose debug hook for automated tests and verification
  useEffect(() => {
    window.__PR_STAGE_DEBUG__ = {
      getState: () => {
        const currentTier = tierRef.current;
        return {
          tier: currentTier,
          active: preset.active && currentTier !== "static" && !contextLost,
          frameCount: telemetryRef.current.frameCount,
          lastFrameMs: telemetryRef.current.lastFrameMs,
          drawCalls: telemetryRef.current.drawCalls,
          triangles: telemetryRef.current.triangles,
          isIdle: telemetryRef.current.isIdle,
          contextLost,
          actId: (preset.sceneId === "landing-story"
            ? getLandingActForProgress(scrollProgressRef.current)
            : getActForProgress(scrollProgressRef.current)
          ).id,
          progress: scrollProgressRef.current,
        };
      },
      setTier: (next: QualityTier) => {
        applyTier(next);
        if (next !== "static" && preset.active) {
          setHasActivated3D(true);
        }
        invalidateBusRef.current?.();
      },
      simulateSlowFrames: () => {
        const downgraded = downgradeTier(tierRef.current);
        applyTier(downgraded);
        return downgraded;
      },
      invalidate: () => {
        invalidateBusRef.current?.();
      },
    };
    return () => {
      delete window.__PR_STAGE_DEBUG__;
    };
  }, [applyTier, contextLost, preset.active, preset.sceneId]);

  const contextValue = useMemo<StageContextValue>(
    () => ({
      tier,
      setTier: applyTier,
      active: preset.active && tier !== "static" && !contextLost,
      contextLost,
      forceStaticFallback: tier === "static" || contextLost,
      invalidateStage: () => {
        invalidateBusRef.current?.();
      },
    }),
    [applyTier, contextLost, preset.active, tier],
  );

  return (
    <StageContext.Provider value={contextValue}>
      <Suspense fallback={null}>
        <StagePathnameSync onPathnameChange={setPathname} />
      </Suspense>
      {hasActivated3D && tier !== "static" && (
        <StageCanvasDynamic
          preset={preset}
          tier={tier}
          contextLost={contextLost}
          progressRef={scrollProgressRef}
          telemetryRef={telemetryRef}
          invalidateBusRef={invalidateBusRef}
          onDowngradeTier={handleDowngradeTier}
          onContextLostChange={setContextLost}
        />
      )}

      {children}

      {debugOpen && (
        <aside
          data-testid="stage-debug-panel"
          aria-label="3D Stage Debug Telemetry"
          className="fixed bottom-4 right-4 z-50 w-72 rounded-[var(--pr-radius-md)] border border-[var(--pr-surface-input-border)] bg-[var(--pr-surface-card)] p-3 font-mono text-xs text-[var(--pr-text-primary)] shadow-[var(--pr-shadow-lg)]"
        >
          <div className="flex items-center justify-between border-b border-[var(--pr-surface-card-border)] pb-1.5 font-bold">
            <span>STAGE DEBUG (D)</span>
            <button
              type="button"
              onClick={() => setDebugOpen(false)}
              className="rounded-[var(--pr-radius-sm)] border border-[var(--pr-surface-input-border)] px-1.5 py-0.5 text-[10px]"
            >
              Hide
            </button>
          </div>
          <dl className="mt-2 space-y-1">
            <div className="flex justify-between">
              <dt className="text-[var(--pr-text-muted)]">Tier</dt>
              <dd className="font-semibold uppercase">{tier}</dd>
            </div>
            <div className="flex justify-between">
              <dt className="text-[var(--pr-text-muted)]">Active / Idle</dt>
              <dd>
                {preset.active ? "active" : "parked"} /{" "}
                {debugSnapshot.isIdle ? "idle" : "animating"}
              </dd>
            </div>
            <div className="flex justify-between">
              <dt className="text-[var(--pr-text-muted)]">Frames / Last ms</dt>
              <dd>
                {debugSnapshot.frameCount} / {debugSnapshot.lastFrameMs}ms
              </dd>
            </div>
            <div className="flex justify-between">
              <dt className="text-[var(--pr-text-muted)]">Calls / Tris</dt>
              <dd>
                {debugSnapshot.drawCalls} / {debugSnapshot.triangles}
              </dd>
            </div>
            <div className="flex justify-between">
              <dt className="text-[var(--pr-text-muted)]">DPR / Max Inst</dt>
              <dd>
                {TIER_BUDGETS[tier].dprCap} / {TIER_BUDGETS[tier].maxInstances}
              </dd>
            </div>
          </dl>
          <div className="mt-2.5 grid grid-cols-4 gap-1">
            {(["high", "medium", "low", "static"] as const).map((t) => (
              <button
                key={t}
                type="button"
                onClick={() => {
                  applyTier(t);
                  if (t !== "static" && preset.active) {
                    setHasActivated3D(true);
                  }
                }}
                className={[
                  "rounded-[var(--pr-radius-sm)] border px-1.5 py-1 text-[10px] uppercase",
                  tier === t
                    ? "border-[var(--pr-brand-primary)] bg-[var(--pr-brand-primary-bg)] font-bold text-[var(--pr-brand-primary-ink)]"
                    : "border-[var(--pr-surface-card-border)] bg-[var(--pr-surface-card-muted)]",
                ].join(" ")}
              >
                {t}
              </button>
            ))}
          </div>
        </aside>
      )}
    </StageContext.Provider>
  );
}
