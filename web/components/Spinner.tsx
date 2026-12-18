/**
 * Spinner — accessible loading indicator.
 */

interface SpinnerProps {
  /** Size in px. Default 20. */
  size?: number;
  label?: string;
  className?: string;
}

export function Spinner({
  size = 20,
  label = "Loading…",
  className = "",
}: SpinnerProps) {
  return (
    <span
      role="status"
      aria-label={label}
      className={["inline-flex items-center justify-center", className].join(
        " ",
      )}
    >
      {/* SVG ring — no image files, purely procedural (RULES rule 43). */}
      <svg
        width={size}
        height={size}
        viewBox="0 0 20 20"
        fill="none"
        aria-hidden="true"
        className="animate-spin"
        style={{ animationDuration: "0.8s" }}
      >
        <circle
          cx="10"
          cy="10"
          r="8"
          stroke="var(--pr-neutral-300)"
          strokeWidth="2.5"
        />
        <path
          d="M10 2a8 8 0 0 1 8 8"
          stroke="var(--pr-brand-primary)"
          strokeWidth="2.5"
          strokeLinecap="round"
        />
      </svg>
      <span className="sr-only">{label}</span>
    </span>
  );
}
