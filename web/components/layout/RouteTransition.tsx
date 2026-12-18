"use client";

/**
 * RouteTransition — flat-colour CSS clip-path wipe between routes.
 *
 * Rules (Prompt 16 T10):
 *  - Flat colour only (zero gradients), total duration 260ms (< 600ms budget)
 *  - Moves focus to the new page heading (`<h1>`) after navigation
 *  - Instant cut (no wipe) under `prefers-reduced-motion: reduce` and on
 *    operational Today routes (`/stores/.../today`) so manager work screens
 *    never pay transition latency
 */
import { usePathname } from "next/navigation";
import { type ReactNode, Suspense, useEffect, useRef, useState } from "react";

function RouteWipeWatcher({
  onWipeChange,
}: {
  onWipeChange: (active: boolean) => void;
}) {
  const pathname = usePathname() ?? "/";
  const prevPathRef = useRef<string>(pathname);

  useEffect(() => {
    if (prevPathRef.current === pathname) return;
    prevPathRef.current = pathname;

    const isTodayRoute =
      pathname.startsWith("/stores/") && pathname.endsWith("/today");
    const reducedMotion =
      typeof window !== "undefined" &&
      typeof window.matchMedia === "function" &&
      window.matchMedia("(prefers-reduced-motion: reduce)").matches;

    const focusHeading = () => {
      const h1 = document.querySelector("main h1");
      if (h1 instanceof HTMLElement) {
        if (!h1.hasAttribute("tabindex")) {
          h1.setAttribute("tabindex", "-1");
        }
        h1.focus({ preventScroll: true });
      }
    };

    if (isTodayRoute || reducedMotion) {
      const raf = requestAnimationFrame(focusHeading);
      return () => cancelAnimationFrame(raf);
    }

    const startRaf = requestAnimationFrame(() => onWipeChange(true));
    const timer = setTimeout(() => {
      onWipeChange(false);
      focusHeading();
    }, 260);

    return () => {
      cancelAnimationFrame(startRaf);
      clearTimeout(timer);
    };
  }, [onWipeChange, pathname]);

  return null;
}

export function RouteTransition({ children }: { children: ReactNode }) {
  const [wiping, setWiping] = useState(false);

  return (
    <>
      <Suspense fallback={null}>
        <RouteWipeWatcher onWipeChange={setWiping} />
      </Suspense>
      {wiping && (
        <div
          aria-hidden="true"
          data-testid="route-wipe-curtain"
          className="pointer-events-none fixed inset-0 z-40 bg-[var(--pr-surface-tape)] transition-[clip-path] duration-200 ease-out"
          style={{ clipPath: "inset(0 0 0 0)" }}
        />
      )}
      {children}
    </>
  );
}
