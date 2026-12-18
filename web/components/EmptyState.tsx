/**
 * EmptyState — shown when a list has zero rows.
 * Uses a barcode-stripe procedural SVG instead of an illustration (RULES F2).
 */

interface EmptyStateProps {
  title?: string;
  description?: string;
}

export function EmptyState({
  title = "No flagged SKUs",
  description = "No phantom stock-outs detected for this store and date.",
}: EmptyStateProps) {
  return (
    <div className="flex flex-col items-center gap-4 py-16 text-center">
      {/* Procedural barcode decoration — no image files */}
      <BarcodeDecoration />
      <div>
        <p className="text-base font-semibold text-[var(--pr-text-primary)]">
          {title}
        </p>
        <p className="mt-1 text-sm text-[var(--pr-text-muted)]">
          {description}
        </p>
      </div>
    </div>
  );
}

function BarcodeDecoration() {
  /* 24 bars of alternating widths — retail-native visual. */
  const bars = [
    2, 1, 3, 1, 2, 1, 1, 2, 1, 3, 1, 1, 2, 1, 2, 1, 3, 1, 1, 2, 1, 2, 1, 3,
  ];
  let x = 0;
  const rects: { x: number; w: number }[] = [];
  bars.forEach((w, i) => {
    if (i % 2 === 0) rects.push({ x, w });
    x += w + 1;
  });

  return (
    <svg
      width={x - 1}
      height={36}
      viewBox={`0 0 ${x - 1} 36`}
      aria-hidden="true"
      className="opacity-20"
    >
      {rects.map((r, i) => (
        <rect
          key={i}
          x={r.x}
          y={0}
          width={r.w}
          height={36}
          fill="var(--pr-neutral-700)"
        />
      ))}
    </svg>
  );
}
