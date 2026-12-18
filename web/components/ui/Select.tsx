"use client";

import * as SelectPrimitive from "@radix-ui/react-select";
import { Icon } from "@/components/ui/Icon";

export interface SelectOption {
  readonly value: string;
  readonly label: string;
  readonly meta?: string;
}

interface SelectProps {
  id?: string;
  ariaLabel: string;
  value: string;
  onValueChange: (value: string) => void;
  options: readonly SelectOption[];
  placeholder?: string;
  disabled?: boolean;
  className?: string;
}

export function Select({
  id,
  ariaLabel,
  value,
  onValueChange,
  options,
  placeholder = "Select…",
  disabled = false,
  className = "",
}: SelectProps) {
  return (
    <SelectPrimitive.Root
      value={value}
      onValueChange={onValueChange}
      disabled={disabled}
    >
      <SelectPrimitive.Trigger
        id={id}
        aria-label={ariaLabel}
        className={[
          "inline-flex min-h-[44px] items-center justify-between gap-2",
          "rounded-[var(--pr-radius-md)] border border-[var(--pr-surface-input-border)]",
          "bg-[var(--pr-surface-card)] px-3 py-2 text-sm font-medium text-[var(--pr-text-primary)]",
          "shadow-[var(--pr-shadow-sm)] transition-colors",
          "hover:bg-[var(--pr-surface-card-muted)]",
          "focus-visible:outline-2 focus-visible:outline-[var(--pr-brand-primary)]",
          "disabled:cursor-not-allowed disabled:opacity-60",
          className,
        ].join(" ")}
      >
        <span className="truncate">
          <SelectPrimitive.Value placeholder={placeholder} />
        </span>
        <SelectPrimitive.Icon className="text-[var(--pr-text-secondary)]">
          <Icon name="chevron-down" size={16} />
        </SelectPrimitive.Icon>
      </SelectPrimitive.Trigger>

      <SelectPrimitive.Portal>
        <SelectPrimitive.Content
          position="popper"
          sideOffset={6}
          className={[
            "z-50 max-h-72 min-w-[var(--radix-select-trigger-width)] overflow-hidden",
            "rounded-[var(--pr-radius-md)] border border-[var(--pr-surface-input-border)]",
            "bg-[var(--pr-surface-card)] shadow-[var(--pr-shadow-lg)]",
          ].join(" ")}
        >
          <SelectPrimitive.Viewport className="p-1">
            {options.map((opt) => (
              <SelectPrimitive.Item
                key={opt.value}
                value={opt.value}
                className={[
                  "relative flex min-h-[40px] cursor-pointer select-none items-center justify-between gap-3",
                  "rounded-[var(--pr-radius-sm)] py-2 pl-8 pr-3 text-sm text-[var(--pr-text-primary)]",
                  "outline-none data-[highlighted]:bg-[var(--pr-surface-row-active)]",
                  "data-[state=checked]:font-semibold data-[state=checked]:text-[var(--pr-brand-primary-ink)]",
                ].join(" ")}
              >
                <SelectPrimitive.ItemIndicator className="absolute left-2.5 inline-flex items-center text-[var(--pr-brand-primary)]">
                  <Icon name="check" size={14} />
                </SelectPrimitive.ItemIndicator>
                <SelectPrimitive.ItemText>{opt.label}</SelectPrimitive.ItemText>
                {opt.meta && (
                  <span className="font-mono text-xs text-[var(--pr-text-muted)]">
                    {opt.meta}
                  </span>
                )}
              </SelectPrimitive.Item>
            ))}
          </SelectPrimitive.Viewport>
        </SelectPrimitive.Content>
      </SelectPrimitive.Portal>
    </SelectPrimitive.Root>
  );
}
