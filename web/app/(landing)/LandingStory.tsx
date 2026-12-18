"use client";

import gsap from "gsap";
import { ScrollTrigger } from "gsap/ScrollTrigger";
import { useEffect, useState } from "react";
import { useStoreShell } from "@/components/layout/StoreShellContext";
import {
  getSelectedSyntheticBox,
  publishSyntheticBoxSelection,
  resolveSyntheticBoxTag,
  type SyntheticShelfTag,
  subscribeSyntheticBoxSelection,
} from "@/lib/landingInspect";
import { subscribeScrollProgress } from "@/lib/motion";
import {
  getLandingActForProgress,
  LANDING_ACT_RANGES,
} from "@/three/cameraPresets";
import type { ShelfBoxState } from "@/three/ShelfInstances";
import { useStageStatus } from "@/three/Stage";
import { Act0 } from "./acts/Act0";
import { Act1 } from "./acts/Act1";
import { Act2 } from "./acts/Act2";
import { Act3 } from "./acts/Act3";
import { Act4 } from "./acts/Act4";
import { Act5 } from "./acts/Act5";
import { Act6 } from "./acts/Act6";
import { Act7 } from "./acts/Act7";
import { Act8 } from "./acts/Act8";
import type { LandingActProps } from "./acts/types";

gsap.registerPlugin(ScrollTrigger);

const PRESET_STATES: readonly ShelfBoxState[] = [1, 1, 2, 3];

export function LandingStory() {
  const { stores, selectedStoreId } = useStoreShell();
  const { forceStaticFallback } = useStageStatus();

  const [activeActIndex, setActiveActIndex] = useState<number>(0);
  const [selectedTag, setSelectedTag] = useState<SyntheticShelfTag>(
    () => getSelectedSyntheticBox() ?? resolveSyntheticBoxTag(0, 1),
  );

  // First store ID from the active DataProvider (never queries local rows/series here)
  const firstStoreId = stores[0]?.store_id || selectedStoreId || "FX-STR-01";

  // Sync act indicator & flat-colour wipe from unified scrollProgressRef
  useEffect(() => {
    return subscribeScrollProgress((progress) => {
      const act = getLandingActForProgress(progress);
      setActiveActIndex(act.index);
    });
  }, []);

  // Listen to 3D carton hover/tap inspection events
  useEffect(() => {
    return subscribeSyntheticBoxSelection((tag) => {
      if (tag) {
        setSelectedTag(tag);
      }
    });
  }, []);

  // Desktop-only (<= 2) ScrollTrigger pinning for Act 2 and hero Act 5; 0 pins on touch/mobile/static
  useEffect(() => {
    if (typeof window === "undefined" || forceStaticFallback) return;

    const reducedMotion =
      typeof window.matchMedia === "function" &&
      window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    const isDesktopFinePointer =
      typeof window.matchMedia === "function" &&
      window.matchMedia(
        "(min-width: 1024px) and (hover: hover) and (pointer: fine)",
      ).matches;
    const hasTouch =
      (typeof navigator !== "undefined" && navigator.maxTouchPoints > 0) ||
      "ontouchstart" in window;

    if (reducedMotion || !isDesktopFinePointer || hasTouch) {
      return;
    }

    const triggers: ScrollTrigger[] = [];
    for (const pinKey of ["act-2", "act-5"]) {
      const el = document.querySelector(`[data-pin-desktop="${pinKey}"]`);
      if (el instanceof HTMLElement) {
        triggers.push(
          ScrollTrigger.create({
            trigger: el,
            start: "top 16%",
            end: "+=30%",
            pin: true,
            pinSpacing: true,
          }),
        );
      }
    }

    return () => {
      for (const t of triggers) {
        t.kill();
      }
    };
  }, [forceStaticFallback]);

  const activeRange =
    LANDING_ACT_RANGES[activeActIndex] ?? LANDING_ACT_RANGES[0];

  const handleSelectPresetBox = (idx: number) => {
    const state = PRESET_STATES[idx % PRESET_STATES.length];
    const tag = resolveSyntheticBoxTag(idx, state);
    setSelectedTag(tag);
    publishSyntheticBoxSelection(tag);
  };

  const sharedActProps = (idx: number): LandingActProps => ({
    isActive: activeActIndex === idx,
    forceStaticFallback,
    selectedTag,
    onSelectPresetBox: handleSelectPresetBox,
    firstStoreId,
  });

  return (
    <div data-testid="landing-story-root" className="relative pb-24">
      {/* Flat-colour progress wipe backdrop (subtle tint in 3D, opaque surface in static tier) */}
      <div
        aria-hidden="true"
        data-testid="landing-wipe-layer"
        data-active-act={activeRange.id}
        className="pointer-events-none fixed inset-0 -z-10 transition-colors duration-300"
        style={{
          backgroundColor: `var(${activeRange.surfaceTokenVar})`,
          opacity: forceStaticFallback ? 1 : 0.14,
        }}
      />

      {/* Sticky subtle horizontal beat progress strip on right on wide screens */}
      <aside
        aria-label="Story progress"
        className="pointer-events-auto mb-6 flex flex-wrap items-center justify-between gap-2 rounded-[var(--pr-radius-md)] border border-[var(--pr-surface-card-border)] bg-[var(--pr-surface-card)] px-3.5 py-2 font-mono text-xs text-[var(--pr-text-secondary)] shadow-[var(--pr-shadow-sm)] lg:max-w-xl"
      >
        <span className="font-semibold text-[var(--pr-text-primary)]">
          ACT {String(activeActIndex).padStart(2, "0")}/08 · {activeRange.title}
        </span>
        <div className="flex items-center gap-1" aria-hidden="true">
          {LANDING_ACT_RANGES.map((act) => (
            <span
              key={act.id}
              className={[
                "h-2 w-4 rounded-[var(--pr-radius-sm)] transition-colors",
                act.index === activeActIndex
                  ? "bg-[var(--pr-brand-primary)]"
                  : act.index < activeActIndex
                    ? "bg-[var(--pr-brand-accent)]"
                    : "bg-[var(--pr-neutral-200)]",
              ].join(" ")}
            />
          ))}
        </div>
      </aside>

      {/* Left-column vertical 9-act flow leaving right half clear for 3D cartons */}
      <div className="space-y-20 sm:space-y-28">
        <Act0 {...sharedActProps(0)} />
        <Act1 {...sharedActProps(1)} />
        <Act2 {...sharedActProps(2)} />
        <Act3 {...sharedActProps(3)} />
        <Act4 {...sharedActProps(4)} />
        <Act5 {...sharedActProps(5)} />
        <Act6 {...sharedActProps(6)} />
        <Act7 {...sharedActProps(7)} />
        <Act8 {...sharedActProps(8)} />
      </div>
    </div>
  );
}
