/**
 * StickerBadge — retail shelf-tag sticker badge for provenance, status, and tags.
 */
import type { ReactNode } from "react";
import { Icon, type IconName } from "@/components/ui/Icon";

type StickerTone = "amber" | "ink" | "ok" | "danger" | "steel" | "paper";

interface StickerBadgeProps {
  tone?: StickerTone;
  icon?: IconName;
  children: ReactNode;
  className?: string;
}

const TONE_CLASSES: Record<StickerTone, string> = {
  amber:
    "bg-[var(--pr-brand-primary-bg)] text-[var(--pr-brand-primary-ink)] border-[var(--pr-brand-primary-border)]",
  ink: "bg-[var(--pr-text-primary)] text-[var(--pr-text-inverse)] border-[var(--pr-text-primary)]",
  ok: "bg-[var(--pr-signal-ok-bg)] text-[var(--pr-signal-ok-fg)] border-[var(--pr-signal-ok-border)]",
  danger:
    "bg-[var(--pr-signal-phantom-bg)] text-[var(--pr-signal-phantom-fg)] border-[var(--pr-signal-phantom-border)]",
  steel:
    "bg-[var(--pr-signal-delisted-bg)] text-[var(--pr-signal-delisted-fg)] border-[var(--pr-signal-delisted-border)]",
  paper:
    "bg-[var(--pr-surface-card-muted)] text-[var(--pr-text-secondary)] border-[var(--pr-surface-input-border)]",
};

export function StickerBadge({
  tone = "paper",
  icon,
  children,
  className = "",
}: StickerBadgeProps) {
  return (
    <span
      className={[
        "inline-flex items-center gap-1.5 rounded-[var(--pr-radius-sm)] border px-2 py-0.5",
        "font-mono text-[11px] font-medium uppercase tracking-wide leading-tight",
        TONE_CLASSES[tone],
        className,
      ].join(" ")}
    >
      {icon && <Icon name={icon} size={12} />}
      <span>{children}</span>
    </span>
  );
}
