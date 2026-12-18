/**
 * Single-loop Lenis + GSAP ScrollTrigger orchestration.
 *
 * Exact wiring (Prompt 16 T3):
 *  - Creates Lenis ONCE with `autoRaf: false`
 *  - `lenis.on("scroll", ScrollTrigger.update)`
 *  - `gsap.ticker.add((time) => lenis.raf(time * 1000))`
 *  - `gsap.ticker.lagSmoothing(0)`
 *  - NO `syncTouch`, NO `ScrollTrigger.normalizeScroll`
 *  - `ScrollTrigger.config({ ignoreMobileResize: true })`
 *  - Disabled under `prefers-reduced-motion: reduce` and on non-opted-in routes (e.g. Today)
 */
import gsap from "gsap";
import { ScrollTrigger } from "gsap/ScrollTrigger";
import Lenis from "lenis";

gsap.registerPlugin(ScrollTrigger);

export const scrollProgressRef = { current: 0 };

type ScrollListener = (progress: number) => void;
const listeners = new Set<ScrollListener>();

export function subscribeScrollProgress(fn: ScrollListener): () => void {
  listeners.add(fn);
  return () => {
    listeners.delete(fn);
  };
}

function emitScrollProgress(progress: number): void {
  scrollProgressRef.current = progress;
  for (const fn of listeners) {
    fn(progress);
  }
}

export function computeNativeScrollProgress(): number {
  if (typeof window === "undefined") return 0;
  const maxScroll = Math.max(
    1,
    document.documentElement.scrollHeight - window.innerHeight,
  );
  return Math.max(0, Math.min(1, window.scrollY / maxScroll));
}

export interface MotionHandle {
  readonly lenisActive: boolean;
  readonly refresh: () => void;
  readonly destroy: () => void;
}

export function initRouteMotion(optedIn: boolean): MotionHandle {
  if (typeof window === "undefined") {
    return { lenisActive: false, refresh: () => {}, destroy: () => {} };
  }

  const reducedMotion =
    typeof window.matchMedia === "function" &&
    window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  ScrollTrigger.config({ ignoreMobileResize: true });

  // Non-opted-in routes (Today's 20, /skeleton, /) and reduced-motion keep native scroll
  if (!optedIn || reducedMotion) {
    emitScrollProgress(0);
    return {
      lenisActive: false,
      refresh: () => {},
      destroy: () => {
        emitScrollProgress(0);
      },
    };
  }

  const lenis = new Lenis({
    autoRaf: false,
    // Explicitly never enable syncTouch so touch devices keep native scrolling
  });

  const onLenisScroll = ({ progress }: { progress: number }) => {
    ScrollTrigger.update();
    const safeProgress = Number.isFinite(progress)
      ? Math.max(0, Math.min(1, progress))
      : computeNativeScrollProgress();
    emitScrollProgress(safeProgress);
  };

  lenis.on("scroll", onLenisScroll);

  const tick = (timeSeconds: number) => {
    lenis.raf(timeSeconds * 1000);
  };
  gsap.ticker.add(tick);
  gsap.ticker.lagSmoothing(0);

  let refreshTimer: ReturnType<typeof setTimeout> | null = null;
  const debouncedRefresh = () => {
    if (refreshTimer !== null) clearTimeout(refreshTimer);
    refreshTimer = setTimeout(() => {
      ScrollTrigger.refresh();
    }, 120);
  };

  if (document.fonts?.ready) {
    void document.fonts.ready.then(debouncedRefresh);
  } else {
    debouncedRefresh();
  }

  const onNativeScrollFallback = () => {
    emitScrollProgress(computeNativeScrollProgress());
  };
  window.addEventListener("scroll", onNativeScrollFallback, { passive: true });

  return {
    lenisActive: true,
    refresh: debouncedRefresh,
    destroy: () => {
      if (refreshTimer !== null) clearTimeout(refreshTimer);
      window.removeEventListener("scroll", onNativeScrollFallback);
      gsap.ticker.remove(tick);
      lenis.off("scroll", onLenisScroll);
      lenis.destroy();
      emitScrollProgress(0);
    },
  };
}
