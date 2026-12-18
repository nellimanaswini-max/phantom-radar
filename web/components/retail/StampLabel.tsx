/**
 * StampLabel — ink-stamped retail classification label.
 * Always pairs an icon + uppercase stamped text so colour is never sole carrier.
 */
import { Icon, type IconName } from "@/components/ui/Icon";
import { type CandidateType, typeBadgeClasses } from "@/lib/tokens";

interface StampLabelProps {
  type: CandidateType;
  isHypothesis?: boolean;
  className?: string;
}

const STAMP_CONFIG: Record<CandidateType, { text: string; icon: IconName }> = {
  phantom: { text: "PHANTOM", icon: "alert-triangle" },
  misplaced: { text: "MISPLACED", icon: "arrow-left-right" },
  delisted: { text: "DELISTED", icon: "archive" },
  "": { text: "UNCLASSIFIED", icon: "help-circle" },
};

export function StampLabel({
  type,
  isHypothesis = false,
  className = "",
}: StampLabelProps) {
  const { bg, fg, border } = typeBadgeClasses(type);
  const { text, icon } = STAMP_CONFIG[type];

  return (
    <span
      className={[
        "inline-flex items-center gap-1.5 rounded-[var(--pr-radius-sm)] border border-dashed px-2 py-1",
        "font-mono text-[11px] font-semibold uppercase tracking-wider leading-none",
        bg,
        fg,
        border,
        className,
      ].join(" ")}
    >
      <Icon name={icon} size={12} />
      <span>{text}</span>
      {isHypothesis && (
        <span className="border-l border-current/30 pl-1.5 text-[10px] font-medium">
          HYPOTHESIS
        </span>
      )}
    </span>
  );
}
