/**
 * Button — primary and secondary variants.
 * Uses CSS custom properties for all colours; no literals.
 */
"use client";

import type { ButtonHTMLAttributes, ReactNode } from "react";

type Variant = "primary" | "secondary" | "ghost";
type Size = "sm" | "md" | "lg";

interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: Variant;
  size?: Size;
  children: ReactNode;
}

const variantClasses: Record<Variant, string> = {
  primary: [
    "bg-[var(--pr-brand-primary)] text-[var(--pr-text-inverse)]",
    "border border-transparent",
    "hover:bg-[var(--pr-brand-primary-hover)]",
    "focus-visible:ring-2 focus-visible:ring-[var(--pr-brand-primary)] focus-visible:ring-offset-2",
    "disabled:opacity-50 disabled:cursor-not-allowed",
  ].join(" "),

  secondary: [
    "bg-[var(--pr-surface-card)] text-[var(--pr-text-primary)]",
    "border border-[var(--pr-surface-input-border)]",
    "hover:bg-[var(--pr-surface-card-muted)]",
    "focus-visible:ring-2 focus-visible:ring-[var(--pr-brand-primary)] focus-visible:ring-offset-2",
    "disabled:opacity-50 disabled:cursor-not-allowed",
  ].join(" "),

  ghost: [
    "bg-transparent text-[var(--pr-text-secondary)]",
    "border border-transparent",
    "hover:bg-[var(--pr-neutral-200)] hover:text-[var(--pr-text-primary)]",
    "focus-visible:ring-2 focus-visible:ring-[var(--pr-brand-primary)] focus-visible:ring-offset-2",
    "disabled:opacity-50 disabled:cursor-not-allowed",
  ].join(" "),
};

const sizeClasses: Record<Size, string> = {
  sm: "min-h-[36px] px-3 text-xs rounded-[var(--pr-radius-sm)]",
  md: "min-h-[44px] px-4 text-sm rounded-[var(--pr-radius-md)]",
  lg: "min-h-[48px] px-6 text-base rounded-[var(--pr-radius-md)]",
};

export function Button({
  variant = "primary",
  size = "md",
  className = "",
  children,
  ...rest
}: ButtonProps) {
  return (
    <button
      className={[
        "inline-flex items-center justify-center gap-2 font-medium transition-colors",
        variantClasses[variant],
        sizeClasses[size],
        className,
      ].join(" ")}
      {...rest}
    >
      {children}
    </button>
  );
}
