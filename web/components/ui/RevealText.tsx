"use client";

/**
 * RevealText — per-line DOM text reveal using CSS clip-path masks and GSAP core.
 *
 * Text is always rendered in the DOM before the WebGL canvas boots; under
 * `prefers-reduced-motion: reduce`, lines appear immediately without animation.
 * Uses only core `gsap` (no paid Club plugins).
 */
import gsap from "gsap";
import { useEffect, useRef } from "react";

interface RevealTextProps {
  lines: readonly string[];
  as?: "h1" | "h2" | "p";
  id?: string;
  className?: string;
}

export function RevealText({
  lines,
  as: Tag = "p",
  id,
  className = "",
}: RevealTextProps) {
  const rootRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    const el = rootRef.current;
    if (!el) return;
    const reducedMotion =
      typeof window !== "undefined" &&
      typeof window.matchMedia === "function" &&
      window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    if (reducedMotion) return;

    const lineNodes = el.querySelectorAll("[data-reveal-line]");
    const tween = gsap.fromTo(
      lineNodes,
      { clipPath: "inset(0 0 100% 0)", y: 12 },
      {
        clipPath: "inset(0 0 0% 0)",
        y: 0,
        duration: 0.45,
        stagger: 0.08,
        ease: "power2.out",
        clearProps: "clipPath,transform",
      },
    );

    return () => {
      tween.kill();
    };
  }, [lines]);

  return (
    <div ref={rootRef}>
      <Tag id={id} className={className}>
        {lines.map((line, idx) => (
          <span
            key={`${idx}-${line}`}
            data-reveal-line
            className="block overflow-hidden"
          >
            {line}
          </span>
        ))}
      </Tag>
    </div>
  );
}
