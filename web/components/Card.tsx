/**
 * Card — raised surface with optional title and footer.
 */
import type { ReactNode } from "react";

interface CardProps {
  children: ReactNode;
  className?: string;
  as?: "div" | "article" | "section";
}

interface CardHeaderProps {
  title: string;
  subtitle?: string;
  action?: ReactNode;
}

interface CardBodyProps {
  children: ReactNode;
  className?: string;
}

interface CardFooterProps {
  children: ReactNode;
  className?: string;
}

export function Card({ children, className = "", as: Tag = "div" }: CardProps) {
  return (
    <Tag
      className={[
        "bg-[var(--pr-surface-card)] border border-[var(--pr-surface-card-border)]",
        "rounded-[var(--pr-radius-lg)] shadow-[var(--pr-shadow-sm)]",
        className,
      ].join(" ")}
    >
      {children}
    </Tag>
  );
}

export function CardHeader({ title, subtitle, action }: CardHeaderProps) {
  return (
    <div className="flex items-start justify-between gap-4 border-b border-[var(--pr-surface-card-border)] px-5 py-4">
      <div>
        <h2 className="text-base font-semibold text-[var(--pr-text-primary)]">
          {title}
        </h2>
        {subtitle && (
          <p className="mt-0.5 text-sm text-[var(--pr-text-muted)]">
            {subtitle}
          </p>
        )}
      </div>
      {action && <div className="shrink-0">{action}</div>}
    </div>
  );
}

export function CardBody({ children, className = "" }: CardBodyProps) {
  return <div className={["px-5 py-4", className].join(" ")}>{children}</div>;
}

export function CardFooter({ children, className = "" }: CardFooterProps) {
  return (
    <div
      className={[
        "border-t border-[var(--pr-surface-card-border)] px-5 py-3 text-sm text-[var(--pr-text-muted)]",
        className,
      ].join(" ")}
    >
      {children}
    </div>
  );
}
