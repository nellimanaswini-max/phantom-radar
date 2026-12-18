"use client";

import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { StampLabel } from "@/components/retail/StampLabel";
import { StickerBadge } from "@/components/retail/StickerBadge";
import { TapeStrip } from "@/components/retail/TapeStrip";
import { Icon } from "@/components/ui/Icon";
import { RevealText } from "@/components/ui/RevealText";
import { attachMagneticHover } from "@/lib/magnetic";
import { subscribeScrollProgress } from "@/lib/motion";
import { ACT_RANGES, getActForProgress } from "@/three/cameraPresets";
import { useStageStatus } from "@/three/Stage";

const ACT_COPY: Record<
  (typeof ACT_RANGES)[number]["id"],
  {
    title: string;
    summary: string;
    type: "phantom" | "misplaced" | "delisted" | "";
  }
> = {
  signal: {
    title: "Silent Shelf Signal",
    summary:
      "ERP shows positive on-hand stock while POS velocity drops to zero across consecutive store-days.",
    type: "",
  },
  onset: {
    title: "Causal Onset Window",
    summary:
      "Two-state log-odds filter isolates the earliest and most likely date the shelf went silent without peeking ahead.",
    type: "misplaced",
  },
  dissolve: {
    title: "Phantom Dissolve & Dotted Shell",
    summary:
      "Virtual carton dissolves along a 3D noise threshold, leaving only a dotted missing-stock outline on the physical shelf.",
    type: "phantom",
  },
  recovery: {
    title: "Manager Check & Recovery",
    summary:
      "Floor verification resets frozen system stock, logs a reorder assumption, and tracks sales recovery.",
    type: "delisted",
  },
};

export function StageLabClient() {
  const { tier, setTier, active, contextLost, forceStaticFallback } =
    useStageStatus();
  const [activeActId, setActiveActId] = useState<string>(ACT_RANGES[0].id);
  const magneticBtnRef = useRef<HTMLAnchorElement | null>(null);

  useEffect(() => {
    return subscribeScrollProgress((progress) => {
      const act = getActForProgress(progress);
      setActiveActId(act.id);
    });
  }, []);

  useEffect(() => {
    return attachMagneticHover(magneticBtnRef.current, 0.22);
  }, []);

  return (
    <div className="relative z-10 space-y-6 pb-24">
      <div className="pointer-events-auto">
        <TapeStrip
          icon="layers"
          label="INTERNAL 3D STAGE LAB — unlinked verification route for persistent canvas, shaders & tier budgets"
        >
          <StickerBadge tone="amber">TIER: {tier.toUpperCase()}</StickerBadge>
          <StickerBadge tone={active ? "ok" : "steel"}>
            {active ? "3D STAGE ACTIVE" : "STATIC FALLBACK"}
          </StickerBadge>
          <span className="font-mono text-[11px]">Press D for telemetry</span>
        </TapeStrip>
      </div>

      {/* Compact editorial masthead leaving open window for the 3D shelf stage */}
      <section className="pointer-events-auto max-w-xl rounded-[var(--pr-radius-lg)] border border-[var(--pr-surface-card-border)] bg-[var(--pr-surface-card)] p-5 shadow-[var(--pr-shadow-md)]">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <StickerBadge tone="paper">PERSISTENT R3F ENGINE</StickerBadge>
          <div className="flex flex-wrap gap-1.5">
            {(["high", "medium", "low", "static"] as const).map((t) => (
              <button
                key={t}
                type="button"
                onClick={() => setTier(t)}
                className={[
                  "min-h-[36px] rounded-[var(--pr-radius-sm)] border px-2.5 py-1 font-mono text-xs uppercase transition-colors",
                  tier === t
                    ? "border-[var(--pr-brand-primary)] bg-[var(--pr-brand-primary-bg)] font-bold text-[var(--pr-brand-primary-ink)]"
                    : "border-[var(--pr-surface-input-border)] bg-[var(--pr-surface-card)] text-[var(--pr-text-secondary)]",
                ].join(" ")}
              >
                {t}
              </button>
            ))}
          </div>
        </div>

        <div className="mt-4 space-y-2.5">
          <RevealText
            as="h1"
            lines={[
              "The Shadow Shelf Stage",
              "Instanced clay, dissolve & dotted outlines",
            ]}
            className="text-2xl font-bold tracking-tight text-[var(--pr-text-primary)] sm:text-3xl"
          />
          <p className="text-sm text-[var(--pr-text-secondary)]">
            Scroll through the four acts below to scrub the dual CatmullRom
            camera rail and drive the phantom-dissolve shader. Hover any carton
            to lift it.
          </p>
        </div>

        <div className="mt-4 flex flex-wrap items-center gap-3">
          <Link
            ref={magneticBtnRef}
            href="/stores"
            className="inline-flex min-h-[44px] items-center gap-2 rounded-[var(--pr-radius-md)] bg-[var(--pr-brand-primary)] px-4 py-2 text-sm font-semibold text-[var(--pr-text-inverse)] transition-transform duration-150 hover:bg-[var(--pr-brand-primary-hover)] hover:no-underline"
          >
            <Icon name="eye" size={16} />
            <span>Back to Today Preview</span>
          </Link>
          <Link
            href="/stores/FX-STR-01/today"
            className="inline-flex min-h-[44px] items-center gap-2 rounded-[var(--pr-radius-md)] border border-[var(--pr-surface-input-border)] bg-[var(--pr-surface-card)] px-4 py-2 text-sm font-semibold text-[var(--pr-text-primary)] hover:bg-[var(--pr-surface-card-muted)] hover:no-underline"
          >
            <Icon name="clipboard-list" size={16} />
            <span>Open Today&apos;s 20 (Quiet Mode)</span>
          </Link>
        </div>
      </section>

      {/* Open stage spacer on active 3D tiers so the instanced shelf is clearly visible */}
      {!forceStaticFallback && (
        <div aria-hidden="true" className="pointer-events-none h-56 sm:h-72" />
      )}

      {/* Complete 2D Static / WebGL-Lost Fallback Poster */}
      {forceStaticFallback && (
        <section
          data-testid="stage-static-poster"
          aria-label="Static 2D Shelf Poster"
          className="pointer-events-auto rounded-[var(--pr-radius-lg)] border border-[var(--pr-brand-primary-border)] bg-[var(--pr-surface-card)] p-5 shadow-[var(--pr-shadow-sm)]"
        >
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="text-lg font-bold text-[var(--pr-text-primary)]">
              {contextLost
                ? "WebGL Context Lost — 2D Poster Fallback Active"
                : "Static Tier — 2D Designed Poster (Zero WebGL Canvas)"}
            </h2>
            <StickerBadge tone="amber">2D POSTER MODE</StickerBadge>
          </div>
          <p className="mt-1.5 text-sm text-[var(--pr-text-secondary)]">
            All shelf states remain readable without a GPU context: solid clay
            items, misplaced hypotheses, and dissolved phantom outlines.
          </p>
          <div className="mt-4 grid grid-cols-2 gap-3 sm:grid-cols-4">
            <div className="rounded-[var(--pr-radius-md)] border border-[var(--pr-surface-card-border)] bg-[var(--pr-surface-card-muted)] p-3">
              <StampLabel type="phantom" />
              <p className="mt-2 font-mono text-xs text-[var(--pr-text-secondary)]">
                32 phantom cartons · dotted shell
              </p>
            </div>
            <div className="rounded-[var(--pr-radius-md)] border border-[var(--pr-surface-card-border)] bg-[var(--pr-surface-card-muted)] p-3">
              <StampLabel type="misplaced" isHypothesis />
              <p className="mt-2 font-mono text-xs text-[var(--pr-text-secondary)]">
                21 misplaced cartons
              </p>
            </div>
            <div className="rounded-[var(--pr-radius-md)] border border-[var(--pr-surface-card-border)] bg-[var(--pr-surface-card-muted)] p-3">
              <StampLabel type="delisted" />
              <p className="mt-2 font-mono text-xs text-[var(--pr-text-secondary)]">
                11 range-delist decoys
              </p>
            </div>
            <div className="rounded-[var(--pr-radius-md)] border border-[var(--pr-surface-card-border)] bg-[var(--pr-surface-card-muted)] p-3">
              <StampLabel type="" />
              <p className="mt-2 font-mono text-xs text-[var(--pr-text-secondary)]">
                116 healthy clay cartons
              </p>
            </div>
          </div>
        </section>
      )}

      {/* Scrollable Act Markers for Camera Rail & Dissolve Scrubbing */}
      <div className="pointer-events-auto max-w-lg space-y-10">
        {ACT_RANGES.map((act) => {
          const copy = ACT_COPY[act.id];
          const isCurrent = activeActId === act.id;
          return (
            <section
              key={act.id}
              data-act-id={act.id}
              className={[
                "min-h-[22vh] rounded-[var(--pr-radius-lg)] border bg-[var(--pr-surface-card)] p-5 shadow-[var(--pr-shadow-sm)] transition-colors",
                isCurrent
                  ? "border-[var(--pr-brand-primary)]"
                  : "border-[var(--pr-surface-card-border)]",
              ].join(" ")}
            >
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span className="font-mono text-xs font-semibold uppercase tracking-wider text-[var(--pr-text-muted)]">
                  {act.label} ({Math.round(act.start * 100)}%–
                  {Math.round(act.end * 100)}%)
                </span>
                <StampLabel type={copy.type} />
              </div>
              <h2 className="mt-2 text-lg font-bold text-[var(--pr-text-primary)]">
                {copy.title}
              </h2>
              <p className="mt-1.5 text-sm text-[var(--pr-text-secondary)]">
                {copy.summary}
              </p>
            </section>
          );
        })}
      </div>
    </div>
  );
}
