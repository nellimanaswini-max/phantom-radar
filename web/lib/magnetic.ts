/**
 * Magnetic hover helper for retail CTA buttons.
 *
 * Strictly disabled on touch / coarse pointers (`pointer: coarse`, `maxTouchPoints > 0`)
 * and when `prefers-reduced-motion: reduce` is active.
 */

export interface MagneticEnvHints {
  readonly isCoarsePointer?: boolean;
  readonly maxTouchPoints?: number;
  readonly prefersReducedMotion?: boolean;
}

export function isMagneticEnabled(hints?: MagneticEnvHints): boolean {
  if (hints) {
    if (hints.prefersReducedMotion) return false;
    if (hints.isCoarsePointer) return false;
    if ((hints.maxTouchPoints ?? 0) > 0) return false;
    return true;
  }

  if (typeof window === "undefined") return false;

  const reduced =
    typeof window.matchMedia === "function" &&
    window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  const coarse =
    typeof window.matchMedia === "function" &&
    window.matchMedia("(pointer: coarse)").matches;
  const hasTouch = (navigator.maxTouchPoints ?? 0) > 0;

  return !reduced && !coarse && !hasTouch;
}

export function attachMagneticHover(
  element: HTMLElement | null,
  strength = 0.22,
): () => void {
  if (!element || !isMagneticEnabled()) {
    return () => {};
  }

  const clampedStrength = Math.max(0.05, Math.min(0.45, strength));

  const onPointerMove = (e: PointerEvent) => {
    if (e.pointerType === "touch") return;
    const rect = element.getBoundingClientRect();
    const dx = (e.clientX - (rect.left + rect.width / 2)) * clampedStrength;
    const dy = (e.clientY - (rect.top + rect.height / 2)) * clampedStrength;
    element.style.transform = `translate3d(${dx.toFixed(1)}px, ${dy.toFixed(1)}px, 0)`;
  };

  const onPointerLeave = () => {
    element.style.transform = "translate3d(0px, 0px, 0px)";
  };

  element.addEventListener("pointermove", onPointerMove);
  element.addEventListener("pointerleave", onPointerLeave);

  return () => {
    element.removeEventListener("pointermove", onPointerMove);
    element.removeEventListener("pointerleave", onPointerLeave);
    element.style.transform = "";
  };
}
