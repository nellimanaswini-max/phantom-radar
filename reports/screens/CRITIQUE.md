# Design Review Critique — Prompts 15 & 19

Reviewed desktop (`1440x900`) and mobile (`390x844`) captures in `reports/screens/`:

- [home-1440x900.png](home-1440x900.png) / [home-390x844.png](home-390x844.png)
- [today-1440x900.png](today-1440x900.png) / [today-390x844.png](today-390x844.png)
- [today-drawer-1440x900.png](today-drawer-1440x900.png)
- [local-drawer-1440x900.png](local-drawer-1440x900.png)

## 1. Anti-Slop Rules (`RULES.md` §F2)

- **Light, warm retail-native surface:** Warm rice-paper background (`hsl(38 33% 97%)`), crisp white shelf cards, masking-tape provenance `TapeStrip`, procedural barcode dividers, perforated `#01..#20` shelf-tag stubs, and dashed ink `StampLabel`s. Zero gradients, zero glassmorphism, zero neon glow, zero emoji icons, zero lorem ipsum.
- **Colour is never sole meaning carrier:** Every `StampLabel` (`PHANTOM`, `MISPLACED`, `DELISTED`, `UNCLASSIFIED`), `StickerBadge`, and verdict status pairs a uniform-stroke `lucide-react` icon (`strokeWidth=1.75`) with explicit text.
- **Copy & honesty:** Every score tooltip explicitly states _"Calibrated hit-chance score on dev stores when learned; deterministic suspicion score in fixtures (never treat an uncalibrated score as a probability)"_. Absent fields in `local` mode (`onset_most_likely`, `peer_store_sales_ratio`, raw observation series) display explicit unavailability or synthetic-fallback notices rather than invented values.

## 2. Colour System & Contrast (`web/lib/tokens.ts` + `scripts/contrast_check.ts`)

- Zero purple, violet, or indigo hues (checked programmatically by Vitest `tokens.test.ts` across `240..320` deg). `delisted` uses cool slate-teal (`hsl(196 ...)`).
- All 35 foreground/background pairs pass `pnpm contrast` (`>= 5.18:1` text, `>= 3.79:1` UI/borders).

## 3. Defects Found in First Pass & Fixed Before Reporting

1. **Invisible CTA link text on saffron button (`home-1440x900.png`, `home-390x844.png`):** Unlayered `a { color: var(--pr-text-link); }` in `globals.css` overrode Tailwind `@layer utilities` `text-[var(--pr-text-inverse)]`. Fixed by wrapping element resets in `@layer base { ... }`.
2. **ECharts annotation overlap (`today-drawer-1440x900.png`):** Repeated `"Promo"` labels, `"Onset Window"`, `"Onset"`, and `"Silent Stretch"` collided at the top edge of the chart, and `dataZoom` used default blue highlight. Fixed by showing `"Promo"` once, moving `"Silent"` to `insideBottomRight`, removing duplicate `"Onset Window"` text, raising `grid.top` to `46`, and styling `dataZoom` with `--pr-brand-primary` / `--pr-brand-primary-bg`.
3. **Mobile heading wrap & evidence truncation (`today-390x844.png`, `PriceTagRow`):** Store ID `FX-STR-01` split across lines on 390px and onset ranges truncated with `...`. Added `whitespace-nowrap` to store IDs and replaced `truncate` with `break-words` / `line-clamp-2` on `<dl>` items.

---

# Design Review Critique — Prompt 16 (`/stage-lab`)

Reviewed desktop (`1440x900` top & scrolled with `D` debug overlay) and mobile (`390x844`) captures in `reports/screens/`:

- [stage-lab-1440x900.png](stage-lab-1440x900.png) / [stage-lab-scrolled-1440x900.png](stage-lab-scrolled-1440x900.png)
- [stage-lab-390x844.png](stage-lab-390x844.png)

## 1. Anti-Slop & Colour Rules (`RULES.md` §F, §F2)

- **Light warm studio backdrop & tokenised shaders:** Uses warm rice-paper `--pr-surface-page` canvas background, terracotta-red `--pr-signal-phantom-fg` for phantom clay cartons and dissolved dotted outlines, saffron ochre `--pr-signal-misplaced-fg` for misplaced items, slate-teal `--pr-signal-delisted-fg` for delisted decoys, and neutral clay `--pr-neutral-300` for healthy items. Zero purple/violet/indigo hues, zero colour literals anywhere inside `web/three/` (enforced by Vitest `tokens.test.ts`), and zero screen-wide gradients.
- **No AI/crypto dark-void cliches:** Soft directional + ambient clay shading without dark glow/bloom overload; crisp white cards anchored over an unobstructed 3D retail bay; no emoji; monospace tabular telemetry (`STAGE DEBUG (D)`).

## 2. Defect Found on First Pass & Fixed Before Reporting

1. **Desktop act grid covered middle cartons (`stage-lab-scrolled-1440x900.png`):** On desktop (`1440x900`), the 2-column `md:grid-cols-2` layout placed Act I–IV cards directly across the center of the instanced shelf, partially obscuring the phantom-dissolve dotted shells as you scroll. Changed the act stack in `web/components/stage/StageLabClient.tsx` to a left-rail editorial column (`max-w-lg space-y-10`), leaving the right side of the 3D shelf unobstructed across all four acts while preserving clean vertical stacking on `390x844` mobile.

---

# Design Review Critique — Prompt 17 (`/` 9-Act Landing)

Reviewed desktop (`1440x900`) and mobile (`390x844`) captures in `reports/screens/`:

- [landing-1440x900.png](landing-1440x900.png) / [landing-390x844.png](landing-390x844.png)
- Per-act captures `landing-acts/act-0..act-8` at `1440x900` and `390x844`.

## 1. Anti-Slop & Colour Rules (`RULES.md` §F2)

- **Light, warm editorial retail aesthetic:** Every act card sits on solid tokenised surfaces (`--pr-surface-page`, `--pr-surface-card`, `--pr-surface-card-muted`, `--pr-surface-tape`) with crisp hairline or dashed retail borders, zero gradients, zero dark void bands, zero glassmorphism, zero purple/violet/indigo hues, and zero emoji.
- **Readable copy & meaningful hero dissolve:** Act 5 (`landing-1440x900.png`) frames half-dissolved terracotta clay cartons directly beside dotted missing-stock shells and an interactive synthetic retail price-tag inspect card (`FX-SKU-0104-1`, `SYNTHETIC EXAMPLE`). In `static` tier (`landing-acts/act-5-1440x900.png`), an inline SVG solid-vs-dotted carton + shadow schematic preserves full comprehension with zero WebGL canvas.

## 2. Defects Found on First Pass & Fixed Before Reporting

1. **Stacked mobile header clipped scrolled cards (`landing-390x844.png`, `act-8-390x844.png`):** On `390x844` viewports, `sticky top-0` kept the 3-row header pinned over the top of scrolled landing cards (`FX-SKU-0104-1`). Changed `header` in `web/components/layout/AppShell.tsx` to `md:sticky md:top-0` so desktop keeps its compact sticky nav bar while phones scroll the header cleanly out of the way.
2. **Duplicate copy typo (`landing-1440x900.png`):** Fixed `"Saffron Roast Roast Coffee 250g"` to `"Saffron Roast Coffee 250g"` in `web/lib/landingInspect.ts`.

---

# Design Review Critique — Prompt 18 (`/stores/[id]/twin`)

Reviewed desktop (`1440x900`) and mobile (`390x844`) captures in `reports/screens/`:

- [twin-1440x900.png](twin-1440x900.png) / [twin-390x844.png](twin-390x844.png)

## 1. Anti-Slop & Colour Rules (`RULES.md` §F2)

- **Warm studio lighting & visual semantic clarity:** Confirmed stock (`state == 0`) sits on crisp shelf planks in neutral clay, while suspected `phantom` (terracotta red), `misplaced` (saffron ochre), and `delisted` (slate-teal) items appear as score-scaled dotted missing-stock silhouettes with radial contact shadows. Zero purple/violet/indigo hues, zero gradients, zero neon glow, zero glassmorphism.
- **Explicit data & budget honesty:** Displays explicit `FILLER: SYNTHETIC FILLER` / `FILLER: CATALOGUE` provenance stickers and tier cap readouts (`300 of 800`, `500 not drawn under LOW cap`), plus a full roving-`tabIndex` accessible SKU index beneath the open canvas window (serving as the primary view in `static` tier).

## 2. Refinement Applied

- **Shelf window spacing & mobile flow (`twin-1440x900.png`, `twin-390x844.png`):** Verified that the `h-56 sm:h-72` open window + bottom-right hover card frames all shelf rows unobstructed between the filter panel and accessible list on desktop, and stacks cleanly without horizontal overflow at `390x844`.
