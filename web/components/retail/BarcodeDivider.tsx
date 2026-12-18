/**
 * BarcodeDivider — procedural SVG retail barcode stripe divider.
 */
interface BarcodeDividerProps {
  code?: string;
  label?: string;
  className?: string;
}

const BAR_WIDTHS = [2, 1, 3, 1, 1, 2, 2, 1, 3, 1, 2, 1, 1, 3, 2, 1];

export function BarcodeDivider({
  code,
  label,
  className = "",
}: BarcodeDividerProps) {
  let x = 0;
  const bars: { x: number; w: number }[] = [];
  BAR_WIDTHS.forEach((w, idx) => {
    if (idx % 2 === 0) {
      bars.push({ x, w });
    }
    x += w + 1;
  });

  return (
    <div
      className={["flex items-center gap-3 py-1", className].join(" ")}
      role="separator"
      aria-label={label ?? "Section divider"}
    >
      <svg
        width={x - 1}
        height={18}
        viewBox={`0 0 ${x - 1} 18`}
        aria-hidden="true"
        className="shrink-0 opacity-75"
      >
        {bars.map((bar, i) => (
          <rect
            key={i}
            x={bar.x}
            y={0}
            width={bar.w}
            height={18}
            fill="var(--pr-neutral-700)"
          />
        ))}
      </svg>

      {(label || code) && (
        <div className="flex items-center gap-2 font-mono text-[11px] uppercase tracking-wider text-[var(--pr-text-muted)]">
          {label && (
            <span className="font-semibold text-[var(--pr-text-secondary)]">
              {label}
            </span>
          )}
          {code && <span>{code}</span>}
        </div>
      )}

      <div className="h-px flex-1 bg-[var(--pr-surface-card-border)]" />
    </div>
  );
}
