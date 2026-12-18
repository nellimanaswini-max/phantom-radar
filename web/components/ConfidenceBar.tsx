/**
 * ConfidenceBar — visual progress bar for a 0–1 confidence value.
 * The number is also shown as DOM text (RULES F rule 37).
 */

interface ConfidenceBarProps {
  /** Value in [0, 1]. */
  value: number;
  /** Show the numeric label? Default true. */
  showLabel?: boolean;
  className?: string;
}

export function ConfidenceBar({
  value,
  showLabel = true,
  className = "",
}: ConfidenceBarProps) {
  const clamped = Math.min(1, Math.max(0, value));
  const pct = Math.round(clamped * 100);

  /*
   * Colour derived from value: green ≥ 0.6, amber 0.3–0.6, red < 0.3.
   * Uses CSS custom properties only — no literals.
   */
  const barColour =
    clamped >= 0.6
      ? "bg-[var(--pr-signal-ok-fg)]"
      : clamped >= 0.3
        ? "bg-[var(--pr-brand-primary)]"
        : "bg-[var(--pr-signal-phantom-fg)]";

  return (
    <div
      className={["flex items-center gap-2", className].join(" ")}
      role="meter"
      aria-valuenow={pct}
      aria-valuemin={0}
      aria-valuemax={100}
      aria-label={`Confidence ${pct}%`}
    >
      <div className="h-1.5 w-24 overflow-hidden rounded-full bg-[var(--pr-neutral-200)]">
        <div
          className={["h-full rounded-full transition-all", barColour].join(
            " ",
          )}
          style={{ width: `${pct}%` }}
        />
      </div>
      {showLabel && (
        <span className="font-mono tabular-nums text-xs font-medium text-[var(--pr-text-muted)]">
          {(clamped * 100).toFixed(1)}%
        </span>
      )}
    </div>
  );
}
