"use client";

import { Button } from "@/components/Button";
import { Icon } from "@/components/ui/Icon";

export default function GlobalError({
  error,
  reset,
}: {
  error: Error & { digest?: string };
  reset: () => void;
}) {
  return (
    <div
      role="alert"
      className="mx-auto my-8 max-w-xl rounded-[var(--pr-radius-lg)] border border-[var(--pr-signal-phantom-border)] bg-[var(--pr-signal-phantom-bg)] p-6"
    >
      <div className="flex items-start gap-3">
        <Icon
          name="shield-alert"
          size={22}
          className="mt-0.5 text-[var(--pr-signal-phantom-fg)]"
        />
        <div className="space-y-3">
          <h1 className="text-lg font-bold text-[var(--pr-signal-phantom-fg)]">
            Something went wrong loading Phantom Radar
          </h1>
          <p className="text-sm text-[var(--pr-text-primary)]">
            {error.message || "Unexpected application error."}
          </p>
          <Button variant="secondary" size="sm" onClick={reset}>
            <Icon name="refresh" size={14} />
            Try again
          </Button>
        </div>
      </div>
    </div>
  );
}
