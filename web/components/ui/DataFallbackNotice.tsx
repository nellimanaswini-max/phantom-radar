"use client";

import { Button } from "@/components/Button";
import { Icon } from "@/components/ui/Icon";
import { useDataSource } from "@/lib/data/DataSourceContext";

export function DataFallbackNotice({
  message,
  title = "Data source unavailable",
}: {
  message: string;
  title?: string;
}) {
  const { source, switchToDemo } = useDataSource();

  return (
    <section
      role="alert"
      data-testid="data-fallback-notice"
      className="pointer-events-auto rounded-[var(--pr-radius-lg)] border border-[var(--pr-signal-phantom-border)] bg-[var(--pr-signal-phantom-bg)] p-4 text-[var(--pr-signal-phantom-fg)] shadow-[var(--pr-shadow-sm)]"
    >
      <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
        <div className="flex items-start gap-2.5">
          <Icon name="alert-triangle" size={18} className="mt-0.5 shrink-0" />
          <div className="space-y-1">
            <h2 className="text-sm font-bold text-[var(--pr-text-primary)]">
              {title}
            </h2>
            <p className="text-xs leading-relaxed text-[var(--pr-signal-phantom-fg)]">
              {message}
            </p>
            {source === "local" && (
              <p className="text-xs text-[var(--pr-text-secondary)]">
                Switch to the bundled offline synthetic snapshot to continue
                without local JSON files.
              </p>
            )}
          </div>
        </div>

        {source === "local" && (
          <div className="shrink-0">
            <Button
              type="button"
              variant="primary"
              size="md"
              data-testid="switch-to-demo-button"
              onClick={switchToDemo}
            >
              <Icon name="package" size={15} />
              <span>Switch to demo data</span>
            </Button>
          </div>
        )}
      </div>
    </section>
  );
}
