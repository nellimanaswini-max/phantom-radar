/**
 * DailyListSkeleton — layout-matched loading placeholder for 20 PriceTagRow items.
 * Reserves exact ticket height to prevent cumulative layout shift (RULES F38).
 */
export function DailyListSkeleton({ rows = 6 }: { rows?: number }) {
  return (
    <div
      className="space-y-2.5"
      role="status"
      aria-label="Loading shelf check list"
    >
      {Array.from({ length: rows }).map((_, idx) => (
        <div
          key={idx}
          className="flex min-h-[82px] animate-pulse items-center justify-between gap-4 rounded-[var(--pr-radius-md)] border border-[var(--pr-surface-card-border)] bg-[var(--pr-surface-card)] px-4 py-3"
        >
          <div className="flex items-center gap-4">
            <div className="h-9 w-10 rounded-[var(--pr-radius-sm)] bg-[var(--pr-neutral-200)]" />
            <div className="space-y-2">
              <div className="h-4 w-36 rounded-[var(--pr-radius-sm)] bg-[var(--pr-neutral-200)]" />
              <div className="h-3.5 w-64 max-w-[55vw] rounded-[var(--pr-radius-sm)] bg-[var(--pr-neutral-150)]" />
            </div>
          </div>
          <div className="hidden h-6 w-24 rounded-[var(--pr-radius-sm)] bg-[var(--pr-neutral-200)] sm:block" />
        </div>
      ))}
    </div>
  );
}
