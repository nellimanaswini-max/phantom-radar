/**
 * Design tokens — single source of truth for Phantom Radar's visual language.
 *
 * Rules (RULES.md F2, rule 40):
 *  - Bright, warm, light-theme base (no dark mode, no purple/violet/indigo).
 *  - No gradient blobs, gradient text, neon glow, or glassmorphism.
 *  - Retail-native vocabulary (shelf tags, barcode stripes, stamps, tape).
 *  - No colour literals anywhere outside this file.
 *  - All text/background pairs >= 4.5:1 WCAG contrast; large text & UI >= 3.0:1.
 */

/** Core brand — warm harvest saffron-amber with accessible dark saffron ink. */
export const BRAND = {
  /** Primary action & focus colour (>= 4.5:1 against white & warm paper). */
  primary: "hsl(28 90% 32%)",
  /** Pressed / hover primary state. */
  primaryHover: "hsl(28 90% 25%)",
  /** Decorative warm saffron accent stripe (used only as non-text bar or with primaryInk). */
  accent: "hsl(38 92% 48%)",
  /** Faint warm saffron tint for active surfaces and highlights. */
  primaryBg: "hsl(38 82% 94%)",
  /** Dark ink for text on primaryBg. */
  primaryInk: "hsl(26 88% 24%)",
  /** Border on primary-tinted surfaces (>= 3:1 against white? Decorative border; interactive borders use primary). */
  primaryBorder: "hsl(32 58% 68%)",
} as const;

/** Neutral warm-paper & ink scale (100 = lightest paper, 900 = deepest ink). */
export const NEUTRAL = {
  "100": "hsl(38 33% 97%)",
  "150": "hsl(36 22% 94%)",
  "200": "hsl(35 16% 89%)",
  "300": "hsl(34 14% 78%)",
  "400": "hsl(32 10% 54%)",
  "500": "hsl(30 9% 39%)",
  "700": "hsl(30 10% 27%)",
  "900": "hsl(30 16% 12%)",
} as const;

/** Signal colours — phantom (red), misplaced (burnt amber), delisted (slate-teal), ok (forest green). */
export const SIGNAL = {
  /** Phantom stock-out: signal red. */
  phantomBg: "hsl(4 78% 95%)",
  phantomFg: "hsl(4 74% 34%)",
  phantomBorder: "hsl(4 52% 48%)",
  /** Misplaced: burnt orange-amber. */
  misplacedBg: "hsl(28 88% 94%)",
  misplacedFg: "hsl(24 86% 30%)",
  misplacedBorder: "hsl(26 70% 42%)",
  /** Delisted: cool slate-teal (hue 196 — strictly non-purple/non-indigo). */
  delistedBg: "hsl(196 24% 94%)",
  delistedFg: "hsl(196 32% 28%)",
  delistedBorder: "hsl(196 24% 44%)",
  /** Confirmed ok / verified green. */
  okBg: "hsl(145 46% 93%)",
  okFg: "hsl(145 58% 25%)",
  okBorder: "hsl(145 45% 36%)",
} as const;

/** Page-level surfaces. */
export const SURFACE = {
  page: NEUTRAL["100"],
  card: "hsl(0 0% 100%)",
  cardMuted: NEUTRAL["150"],
  cardBorder: NEUTRAL["200"],
  /** Subtle border for interactive inputs (>= 3:1 against card). */
  inputBorder: "hsl(32 12% 50%)",
  /** Active shelf-edge row tint. */
  rowActive: "hsl(38 75% 95%)",
  /** Masking-tape strip background. */
  tape: "hsl(43 72% 90%)",
  tapeBorder: "hsl(40 36% 62%)",
} as const;

/** Typography ink colours. */
export const TEXT = {
  primary: NEUTRAL["900"],
  secondary: NEUTRAL["700"],
  muted: NEUTRAL["500"],
  inverse: "hsl(0 0% 100%)",
  link: BRAND.primary,
} as const;

/** Font family CSS variables (bound via next/font/local in app/layout.tsx). */
export const FONTS = {
  display: "var(--font-bricolage)",
  sans: "var(--font-dm-sans)",
  mono: "var(--font-jetbrains-mono)",
} as const;

/** Spacing scale in px. */
export const SPACE = {
  "1": "4px",
  "2": "8px",
  "3": "12px",
  "4": "16px",
  "5": "20px",
  "6": "24px",
  "8": "32px",
  "10": "40px",
  "12": "48px",
  "16": "64px",
} as const;

/** Border-radius scale. */
export const RADIUS = {
  sm: "4px",
  md: "8px",
  lg: "12px",
  full: "9999px",
} as const;

/** Shadow scale (crisp paper elevation, no neon glow). */
export const SHADOW = {
  sm: "0 1px 2px 0 hsl(30 16% 12% / 0.06)",
  md: "0 2px 8px 0 hsl(30 16% 12% / 0.09)",
  lg: "0 6px 20px 0 hsl(30 16% 12% / 0.12)",
} as const;

/** Type scale (font-size / line-height pairs). */
export const TYPE = {
  xs: ["11px", "16px"],
  sm: ["13px", "20px"],
  base: ["15px", "24px"],
  lg: ["17px", "26px"],
  xl: ["20px", "30px"],
  "2xl": ["24px", "34px"],
  "3xl": ["32px", "40px"],
} as const;

/** All named tokens keyed by CSS custom property name. */
export const CSS_VARS: Readonly<Record<string, string>> = {
  "--pr-brand-primary": BRAND.primary,
  "--pr-brand-primary-hover": BRAND.primaryHover,
  "--pr-brand-accent": BRAND.accent,
  "--pr-brand-primary-bg": BRAND.primaryBg,
  "--pr-brand-primary-ink": BRAND.primaryInk,
  "--pr-brand-primary-border": BRAND.primaryBorder,

  "--pr-neutral-100": NEUTRAL["100"],
  "--pr-neutral-150": NEUTRAL["150"],
  "--pr-neutral-200": NEUTRAL["200"],
  "--pr-neutral-300": NEUTRAL["300"],
  "--pr-neutral-400": NEUTRAL["400"],
  "--pr-neutral-500": NEUTRAL["500"],
  "--pr-neutral-700": NEUTRAL["700"],
  "--pr-neutral-900": NEUTRAL["900"],

  "--pr-signal-phantom-bg": SIGNAL.phantomBg,
  "--pr-signal-phantom-fg": SIGNAL.phantomFg,
  "--pr-signal-phantom-border": SIGNAL.phantomBorder,
  "--pr-signal-misplaced-bg": SIGNAL.misplacedBg,
  "--pr-signal-misplaced-fg": SIGNAL.misplacedFg,
  "--pr-signal-misplaced-border": SIGNAL.misplacedBorder,
  "--pr-signal-delisted-bg": SIGNAL.delistedBg,
  "--pr-signal-delisted-fg": SIGNAL.delistedFg,
  "--pr-signal-delisted-border": SIGNAL.delistedBorder,
  "--pr-signal-ok-bg": SIGNAL.okBg,
  "--pr-signal-ok-fg": SIGNAL.okFg,
  "--pr-signal-ok-border": SIGNAL.okBorder,

  "--pr-surface-page": SURFACE.page,
  "--pr-surface-card": SURFACE.card,
  "--pr-surface-card-muted": SURFACE.cardMuted,
  "--pr-surface-card-border": SURFACE.cardBorder,
  "--pr-surface-input-border": SURFACE.inputBorder,
  "--pr-surface-row-active": SURFACE.rowActive,
  "--pr-surface-tape": SURFACE.tape,
  "--pr-surface-tape-border": SURFACE.tapeBorder,

  "--pr-text-primary": TEXT.primary,
  "--pr-text-secondary": TEXT.secondary,
  "--pr-text-muted": TEXT.muted,
  "--pr-text-inverse": TEXT.inverse,
  "--pr-text-link": TEXT.link,

  "--pr-shadow-sm": SHADOW.sm,
  "--pr-shadow-md": SHADOW.md,
  "--pr-shadow-lg": SHADOW.lg,

  "--pr-radius-sm": RADIUS.sm,
  "--pr-radius-md": RADIUS.md,
  "--pr-radius-lg": RADIUS.lg,
  "--pr-radius-full": RADIUS.full,
} as const;

export interface ContrastPair {
  readonly id: string;
  readonly fg: string;
  readonly bg: string;
  readonly kind: "text" | "large-text" | "ui";
  readonly minRatio: number;
}

/**
 * Exhaustive list of foreground/background token pairs verified by
 * `scripts/contrast_check.ts` (`pnpm contrast`) in lint and CI.
 */
export const CONTRAST_PAIRS: readonly ContrastPair[] = [
  {
    id: "text.primary on surface.page",
    fg: TEXT.primary,
    bg: SURFACE.page,
    kind: "text",
    minRatio: 4.5,
  },
  {
    id: "text.secondary on surface.page",
    fg: TEXT.secondary,
    bg: SURFACE.page,
    kind: "text",
    minRatio: 4.5,
  },
  {
    id: "text.muted on surface.page",
    fg: TEXT.muted,
    bg: SURFACE.page,
    kind: "text",
    minRatio: 4.5,
  },
  {
    id: "text.link on surface.page",
    fg: TEXT.link,
    bg: SURFACE.page,
    kind: "text",
    minRatio: 4.5,
  },

  {
    id: "text.primary on surface.card",
    fg: TEXT.primary,
    bg: SURFACE.card,
    kind: "text",
    minRatio: 4.5,
  },
  {
    id: "text.secondary on surface.card",
    fg: TEXT.secondary,
    bg: SURFACE.card,
    kind: "text",
    minRatio: 4.5,
  },
  {
    id: "text.muted on surface.card",
    fg: TEXT.muted,
    bg: SURFACE.card,
    kind: "text",
    minRatio: 4.5,
  },
  {
    id: "text.link on surface.card",
    fg: TEXT.link,
    bg: SURFACE.card,
    kind: "text",
    minRatio: 4.5,
  },

  {
    id: "text.primary on surface.cardMuted",
    fg: TEXT.primary,
    bg: SURFACE.cardMuted,
    kind: "text",
    minRatio: 4.5,
  },
  {
    id: "text.secondary on surface.cardMuted",
    fg: TEXT.secondary,
    bg: SURFACE.cardMuted,
    kind: "text",
    minRatio: 4.5,
  },
  {
    id: "text.muted on surface.cardMuted",
    fg: TEXT.muted,
    bg: SURFACE.cardMuted,
    kind: "text",
    minRatio: 4.5,
  },

  {
    id: "text.primary on surface.rowActive",
    fg: TEXT.primary,
    bg: SURFACE.rowActive,
    kind: "text",
    minRatio: 4.5,
  },
  {
    id: "text.secondary on surface.rowActive",
    fg: TEXT.secondary,
    bg: SURFACE.rowActive,
    kind: "text",
    minRatio: 4.5,
  },
  {
    id: "text.muted on surface.rowActive",
    fg: TEXT.muted,
    bg: SURFACE.rowActive,
    kind: "text",
    minRatio: 4.5,
  },

  {
    id: "text.primary on surface.tape",
    fg: TEXT.primary,
    bg: SURFACE.tape,
    kind: "text",
    minRatio: 4.5,
  },
  {
    id: "text.secondary on surface.tape",
    fg: TEXT.secondary,
    bg: SURFACE.tape,
    kind: "text",
    minRatio: 4.5,
  },

  {
    id: "text.inverse on brand.primary",
    fg: TEXT.inverse,
    bg: BRAND.primary,
    kind: "text",
    minRatio: 4.5,
  },
  {
    id: "text.inverse on brand.primaryHover",
    fg: TEXT.inverse,
    bg: BRAND.primaryHover,
    kind: "text",
    minRatio: 4.5,
  },
  {
    id: "brand.primaryInk on brand.primaryBg",
    fg: BRAND.primaryInk,
    bg: BRAND.primaryBg,
    kind: "text",
    minRatio: 4.5,
  },
  {
    id: "text.primary on brand.accent (stamp ink)",
    fg: TEXT.primary,
    bg: BRAND.accent,
    kind: "text",
    minRatio: 4.5,
  },

  {
    id: "text.inverse on text.primary (tooltip)",
    fg: TEXT.inverse,
    bg: TEXT.primary,
    kind: "text",
    minRatio: 4.5,
  },
  {
    id: "text.secondary on neutral.200 (untyped badge)",
    fg: TEXT.secondary,
    bg: NEUTRAL["200"],
    kind: "text",
    minRatio: 4.5,
  },

  {
    id: "signal.phantomFg on signal.phantomBg",
    fg: SIGNAL.phantomFg,
    bg: SIGNAL.phantomBg,
    kind: "text",
    minRatio: 4.5,
  },
  {
    id: "signal.misplacedFg on signal.misplacedBg",
    fg: SIGNAL.misplacedFg,
    bg: SIGNAL.misplacedBg,
    kind: "text",
    minRatio: 4.5,
  },
  {
    id: "signal.delistedFg on signal.delistedBg",
    fg: SIGNAL.delistedFg,
    bg: SIGNAL.delistedBg,
    kind: "text",
    minRatio: 4.5,
  },
  {
    id: "signal.okFg on signal.okBg",
    fg: SIGNAL.okFg,
    bg: SIGNAL.okBg,
    kind: "text",
    minRatio: 4.5,
  },

  // Large display & UI indicator thresholds (>= 3.0:1)
  {
    id: "brand.primary on surface.page (focus ring / UI)",
    fg: BRAND.primary,
    bg: SURFACE.page,
    kind: "ui",
    minRatio: 3.0,
  },
  {
    id: "surface.inputBorder on surface.card (input border)",
    fg: SURFACE.inputBorder,
    bg: SURFACE.card,
    kind: "ui",
    minRatio: 3.0,
  },
  {
    id: "signal.phantomBorder on surface.card (stamp UI)",
    fg: SIGNAL.phantomBorder,
    bg: SURFACE.card,
    kind: "ui",
    minRatio: 3.0,
  },
  {
    id: "signal.misplacedBorder on surface.card (stamp UI)",
    fg: SIGNAL.misplacedBorder,
    bg: SURFACE.card,
    kind: "ui",
    minRatio: 3.0,
  },
  {
    id: "signal.delistedBorder on surface.card (stamp UI)",
    fg: SIGNAL.delistedBorder,
    bg: SURFACE.card,
    kind: "ui",
    minRatio: 3.0,
  },
  {
    id: "signal.okBorder on surface.card (stamp UI)",
    fg: SIGNAL.okBorder,
    bg: SURFACE.card,
    kind: "ui",
    minRatio: 3.0,
  },
  {
    id: "signal.okFg on neutral.200 (confidence bar)",
    fg: SIGNAL.okFg,
    bg: NEUTRAL["200"],
    kind: "ui",
    minRatio: 3.0,
  },
  {
    id: "brand.primary on neutral.200 (confidence bar)",
    fg: BRAND.primary,
    bg: NEUTRAL["200"],
    kind: "ui",
    minRatio: 3.0,
  },
  {
    id: "signal.phantomFg on neutral.200 (confidence bar)",
    fg: SIGNAL.phantomFg,
    bg: NEUTRAL["200"],
    kind: "ui",
    minRatio: 3.0,
  },
] as const;

export type CandidateType = "phantom" | "misplaced" | "delisted" | "";

/** Returns Tailwind utility classes mapped to CSS custom properties for a candidate type. */
export function typeBadgeClasses(type: CandidateType): {
  bg: string;
  fg: string;
  border: string;
  bar: string;
} {
  switch (type) {
    case "phantom":
      return {
        bg: "bg-[var(--pr-signal-phantom-bg)]",
        fg: "text-[var(--pr-signal-phantom-fg)]",
        border: "border-[var(--pr-signal-phantom-border)]",
        bar: "bg-[var(--pr-signal-phantom-fg)]",
      };
    case "misplaced":
      return {
        bg: "bg-[var(--pr-signal-misplaced-bg)]",
        fg: "text-[var(--pr-signal-misplaced-fg)]",
        border: "border-[var(--pr-signal-misplaced-border)]",
        bar: "bg-[var(--pr-signal-misplaced-fg)]",
      };
    case "delisted":
      return {
        bg: "bg-[var(--pr-signal-delisted-bg)]",
        fg: "text-[var(--pr-signal-delisted-fg)]",
        border: "border-[var(--pr-signal-delisted-border)]",
        bar: "bg-[var(--pr-signal-delisted-fg)]",
      };
    default:
      return {
        bg: "bg-[var(--pr-neutral-200)]",
        fg: "text-[var(--pr-text-secondary)]",
        border: "border-[var(--pr-surface-input-border)]",
        bar: "bg-[var(--pr-neutral-400)]",
      };
  }
}

/** Human-readable labels for each predicted_type value. */
export const TYPE_LABELS: Record<CandidateType, string> = {
  phantom: "Phantom",
  misplaced: "Misplaced",
  delisted: "Delisted",
  "": "Unclassified",
};

/** Parse an `hsl(H S% L%)` string from tokens.ts into normalized [0..1] RGB. */
export function tokenHslToRgbFloat(hslValue: string): [number, number, number] {
  const match = /^hsl\(\s*([0-9.]+)\s+([0-9.]+)%\s+([0-9.]+)%\s*\)$/i.exec(
    hslValue.trim(),
  );
  if (!match) {
    return [0.2, 0.2, 0.2];
  }
  const h = (((Number.parseFloat(match[1]) % 360) + 360) % 360) / 360;
  const s = Number.parseFloat(match[2]) / 100;
  const l = Number.parseFloat(match[3]) / 100;

  if (s === 0) return [l, l, l];
  const q = l < 0.5 ? l * (1 + s) : l + s - l * s;
  const p = 2 * l - q;
  const channel = (tRaw: number): number => {
    let t = tRaw;
    if (t < 0) t += 1;
    if (t > 1) t -= 1;
    if (t < 1 / 6) return p + (q - p) * 6 * t;
    if (t < 1 / 2) return q;
    if (t < 2 / 3) return p + (q - p) * (2 / 3 - t) * 6;
    return p;
  };
  return [channel(h + 1 / 3), channel(h), channel(h - 1 / 3)];
}

/** Resolve a CSS custom property declared in CSS_VARS to normalized [0..1] RGB. */
export function resolveCssVarRgbFloat(
  cssVarName: keyof typeof CSS_VARS | string,
): [number, number, number] {
  if (typeof window !== "undefined") {
    const computed = getComputedStyle(document.documentElement)
      .getPropertyValue(cssVarName)
      .trim();
    if (computed.startsWith("hsl(")) {
      return tokenHslToRgbFloat(computed);
    }
  }
  const fallback = CSS_VARS[cssVarName] ?? NEUTRAL["900"];
  return tokenHslToRgbFloat(fallback);
}
