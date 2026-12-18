/**
 * TapeStrip — masking-tape shelf note strip for provenance and demo notices.
 */
import type { ReactNode } from "react";
import { Icon, type IconName } from "@/components/ui/Icon";

interface TapeStripProps {
  icon?: IconName;
  label: string;
  children?: ReactNode;
  className?: string;
}

export function TapeStrip({
  icon = "info",
  label,
  children,
  className = "",
}: TapeStripProps) {
  return (
    <div
      className={[
        "flex flex-wrap items-center justify-between gap-2",
        "border-y border-dashed border-[var(--pr-surface-tape-border)]",
        "bg-[var(--pr-surface-tape)] px-3.5 py-2 text-xs text-[var(--pr-text-primary)]",
        className,
      ].join(" ")}
    >
      <div className="flex items-center gap-2 font-medium">
        <Icon
          name={icon}
          size={14}
          className="text-[var(--pr-brand-primary)]"
        />
        <span>{label}</span>
      </div>
      {children && (
        <div className="flex flex-wrap items-center gap-2 text-[var(--pr-text-secondary)]">
          {children}
        </div>
      )}
    </div>
  );
}
