"use client";

import * as TooltipPrimitive from "@radix-ui/react-tooltip";
import * as VisuallyHidden from "@radix-ui/react-visually-hidden";
import type { ReactNode } from "react";
import { Icon } from "@/components/ui/Icon";

export function TooltipProvider({ children }: { children: ReactNode }) {
  return (
    <TooltipPrimitive.Provider delayDuration={180}>
      {children}
    </TooltipPrimitive.Provider>
  );
}

interface InfoTooltipProps {
  label: string;
  content: string;
}

export function InfoTooltip({ label, content }: InfoTooltipProps) {
  return (
    <TooltipPrimitive.Root>
      <TooltipPrimitive.Trigger asChild>
        <button
          type="button"
          className={[
            "inline-flex h-6 w-6 items-center justify-center rounded-[var(--pr-radius-full)]",
            "text-[var(--pr-text-muted)] transition-colors",
            "hover:bg-[var(--pr-surface-card-muted)] hover:text-[var(--pr-text-primary)]",
          ].join(" ")}
        >
          <Icon name="info" size={14} />
          <VisuallyHidden.Root>{label}</VisuallyHidden.Root>
        </button>
      </TooltipPrimitive.Trigger>
      <TooltipPrimitive.Portal>
        <TooltipPrimitive.Content
          sideOffset={6}
          className={[
            "z-50 max-w-xs rounded-[var(--pr-radius-md)]",
            "bg-[var(--pr-text-primary)] px-3 py-2 text-xs leading-snug text-[var(--pr-text-inverse)]",
            "shadow-[var(--pr-shadow-md)]",
          ].join(" ")}
        >
          {content}
          <TooltipPrimitive.Arrow className="fill-[var(--pr-text-primary)]" />
        </TooltipPrimitive.Content>
      </TooltipPrimitive.Portal>
    </TooltipPrimitive.Root>
  );
}
