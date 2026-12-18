"use client";

import type { ReactNode } from "react";
import { StampLabel } from "@/components/retail/StampLabel";
import { StickerBadge } from "@/components/retail/StickerBadge";
import { RevealText } from "@/components/ui/RevealText";
import type { PredictedType } from "@/lib/data/schemas";

interface ActShellCardProps {
  readonly actIndex: number;
  readonly eyebrow: string;
  readonly title: string;
  readonly stampType?: PredictedType;
  readonly isHypothesis?: boolean;
  readonly surfaceVar:
    | "--pr-surface-page"
    | "--pr-surface-card"
    | "--pr-surface-card-muted"
    | "--pr-surface-tape";
  readonly pinDesktopAttr?: "act-2" | "act-5";
  readonly isActive: boolean;
  readonly wide?: boolean;
  readonly children: ReactNode;
}

export function ActShellCard({
  actIndex,
  eyebrow,
  title,
  stampType,
  isHypothesis = false,
  surfaceVar,
  pinDesktopAttr,
  isActive,
  wide = false,
  children,
}: ActShellCardProps) {
  return (
    <section
      id={`landing-act-${actIndex}`}
      data-testid={`landing-act-${actIndex}`}
      data-act-index={actIndex}
      data-pin-desktop={pinDesktopAttr}
      aria-labelledby={`landing-act-title-${actIndex}`}
      className="pointer-events-auto scroll-mt-24"
    >
      <div
        className={[
          "rounded-[var(--pr-radius-lg)] border p-5 transition-colors duration-200 sm:p-6",
          wide ? "max-w-2xl" : "max-w-lg",
          isActive
            ? "border-[var(--pr-brand-primary)] shadow-[var(--pr-shadow-md)]"
            : "border-[var(--pr-surface-card-border)] shadow-[var(--pr-shadow-sm)]",
        ].join(" ")}
        style={{ backgroundColor: `var(${surfaceVar})` }}
      >
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex flex-wrap items-center gap-2">
            <StickerBadge tone="paper">
              ACT {String(actIndex).padStart(2, "0")} / 08
            </StickerBadge>
            <span className="font-mono text-[11px] font-semibold uppercase tracking-wider text-[var(--pr-text-muted)]">
              {eyebrow}
            </span>
          </div>
          {stampType !== undefined && (
            <StampLabel type={stampType} isHypothesis={isHypothesis} />
          )}
        </div>

        <RevealText
          as="h2"
          id={`landing-act-title-${actIndex}`}
          className="mt-3 text-xl font-bold tracking-tight text-[var(--pr-text-primary)] sm:text-2xl"
          lines={[title]}
        />

        <div className="mt-2.5 space-y-3 text-sm leading-relaxed text-[var(--pr-text-secondary)]">
          {children}
        </div>
      </div>
    </section>
  );
}
