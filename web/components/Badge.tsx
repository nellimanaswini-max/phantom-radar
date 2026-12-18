/**
 * Badge — inline label for candidate types and status.
 * Colour is never the sole meaning carrier: each variant also has a text label.
 */
import type { CandidateType } from "@/lib/tokens";
import { typeBadgeClasses, TYPE_LABELS } from "@/lib/tokens";

interface BadgeProps {
  type: CandidateType;
  /** Overrides the default label derived from `type`. */
  label?: string;
  className?: string;
}

/**
 * Glyph marks so the badge still conveys meaning without colour.
 * Uses plain ASCII so no font-dependent rendering occurs.
 */
const TYPE_GLYPHS: Record<CandidateType, string> = {
  phantom: "!",
  misplaced: "~",
  delisted: "–",
  "": "?",
};

export function Badge({ type, label, className = "" }: BadgeProps) {
  const { bg, fg, border } = typeBadgeClasses(type);
  const displayLabel = label ?? TYPE_LABELS[type];
  const glyph = TYPE_GLYPHS[type];

  return (
    <span
      className={[
        "inline-flex items-center gap-1 rounded-full border px-2 py-0.5 text-xs font-medium leading-tight",
        bg,
        fg,
        border,
        className,
      ].join(" ")}
    >
      <span aria-hidden="true" className="font-bold">
        {glyph}
      </span>
      {displayLabel}
    </span>
  );
}
