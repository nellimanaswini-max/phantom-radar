# ADR 0010 — Fonts, Colour Palette, WCAG Contrast, and Icon Set

- **Status:** Accepted
- **Date:** 2026-12-18
- **Related Prompt:** Prompt 15 (Frontend-only Design System & App Shell)

## Context

`RULES.md` §F2 requires a bright, warm, light-theme retail-native visual system with zero purple/violet/indigo hues, zero gradients (beyond same-hue tonal steps), zero glassmorphism, and zero emoji icons, with contrast verified programmatically by `scripts/contrast_check.ts` (`pnpm contrast`) in lint and CI.

In addition, builds must remain reproducible offline and without external network font fetches at runtime or build time.

## Decision

### 1. Self-Hosted Typography (`next/font/local` + `@fontsource-variable/*`)
All three font families are self-hosted via `next/font/local` in `web/app/layout.tsx` referencing variable WOFF2 binaries from pinned `@fontsource-variable/*` packages (no runtime Google Fonts CDN calls):

| Role | Family | Package & Version | Licence | CSS Variable |
|---|---|---|---|---|
| Display / Headings | **Bricolage Grotesque** | `@fontsource-variable/bricolage-grotesque` `5.3.2` | SIL Open Font License 1.1 (`OFL-1.1`) | `--font-bricolage` |
| Body / UI | **DM Sans** | `@fontsource-variable/dm-sans` `5.3.1` | SIL Open Font License 1.1 (`OFL-1.1`) | `--font-dm-sans` |
| Mono / SKU / Numbers | **JetBrains Mono** | `@fontsource-variable/jetbrains-mono` `5.3.1` | SIL Open Font License 1.1 (`OFL-1.1`) | `--font-jetbrains-mono` |

### 2. Icon Set (`web/components/ui/Icon.tsx`)
- **Library:** `lucide-react` `1.94.0`
- **Licence:** ISC (`LICENSE` in `node_modules/lucide-react`)
- **Uniform Stroke Weight:** `ICON_STROKE_WIDTH = 1.75` enforced globally in `web/components/ui/Icon.tsx` across all UI and retail stamp icons.

### 3. Contrast-Verified Colour Tokens (`web/lib/tokens.ts`)
Earlier draft tokens used `hsl(38 90% 46%)` for `BRAND.primary` and `hsl(35 5% 50%)` for `NEUTRAL["500"]`, which failed WCAG AA 4.5:1 on white/warm-paper surfaces (~2.69:1 and ~3.7:1). The final canonical token values (all verified >= 4.5:1 for text and >= 3.0:1 for UI/borders by `scripts/contrast_check.ts`):

- **Brand (Saffron / Harvest Amber):**
  - `BRAND.primary`: `hsl(28 90% 32%)` (6.07:1 white-on-primary, 5.73:1 on `surface.page`)
  - `BRAND.primaryHover`: `hsl(28 90% 25%)` (8.53:1 white-on-hover)
  - `BRAND.accent`: `hsl(38 92% 48%)` (7.04:1 with `TEXT.primary` stamp ink; never used with white text)
  - `BRAND.primaryBg`: `hsl(38 82% 94%)` paired with `BRAND.primaryInk`: `hsl(26 88% 24%)` (8.44:1)
  - `BRAND.primaryBorder`: `hsl(32 58% 68%)`
- **Neutrals & Warm-Paper Surfaces:**
  - `NEUTRAL["100"]` / `SURFACE.page`: `hsl(38 33% 97%)`
  - `NEUTRAL["150"]` / `SURFACE.cardMuted`: `hsl(36 22% 94%)`
  - `NEUTRAL["200"]` / `SURFACE.cardBorder`: `hsl(35 16% 89%)`
  - `NEUTRAL["300"]`: `hsl(34 14% 78%)`, `NEUTRAL["400"]`: `hsl(32 10% 54%)`
  - `NEUTRAL["500"]` / `TEXT.muted`: `hsl(30 9% 39%)` (5.55:1 on `page`, 5.88:1 on `card`, 5.18:1 on `cardMuted`)
  - `NEUTRAL["700"]` / `TEXT.secondary`: `hsl(30 10% 27%)` (8.89:1 on `page`)
  - `NEUTRAL["900"]` / `TEXT.primary`: `hsl(30 16% 12%)` (15.45:1 on `page`, 16.38:1 on `card`)
  - `SURFACE.card`: `hsl(0 0% 100%)`, `SURFACE.inputBorder`: `hsl(32 12% 50%)` (3.79:1 UI border)
  - `SURFACE.rowActive`: `hsl(38 75% 95%)`, `SURFACE.tape`: `hsl(43 72% 90%)`, `SURFACE.tapeBorder`: `hsl(40 36% 62%)`
- **Signals (no purple, violet, or indigo):**
  - `phantom`: bg `hsl(4 78% 95%)`, fg `hsl(4 74% 34%)` (7.16:1), border `hsl(4 52% 48%)` (5.31:1)
  - `misplaced`: bg `hsl(28 88% 94%)`, fg `hsl(24 86% 30%)` (6.50:1), border `hsl(26 70% 42%)` (4.45:1)
  - `delisted` (slate-teal hue 196): bg `hsl(196 24% 94%)`, fg `hsl(196 32% 28%)` (7.38:1), border `hsl(196 24% 44%)` (4.48:1)
  - `ok`: bg `hsl(145 46% 93%)`, fg `hsl(145 58% 25%)` (6.27:1), border `hsl(145 45% 36%)` (4.54:1)

## Consequences

- `pnpm contrast` (`node ../scripts/contrast_check.ts`) runs inside `make lint-web` and CI `web` job, blocking merges if any contrast pair regresses.
- `next/font/local` bundles the three variable fonts directly into `.next/static/media/`, eliminating external font network requests at build and runtime.
