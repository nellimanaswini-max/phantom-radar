# Phantom Radar Frontend Architecture & Data Layer

This frontend runs standalone (`cd web && pnpm dev`) with **no backend server, no login, no cookies, and no external runtime requests**.

## 1. Design System & Tokens

- **Canonical Tokens (`web/lib/tokens.ts` + `web/app/globals.css`):** Bright warm-paper base (`--pr-surface-page`), deep ink (`--pr-text-primary`), harvest saffron primary (`--pr-brand-primary`), and signal colours for `phantom`, `misplaced`, `delisted`, and `ok`. Purple, violet, indigo, neon glow, gradients, and glassmorphism are prohibited (`RULES.md` §F2).
- **Self-Hosted Typography (`web/app/layout.tsx`):** `Bricolage Grotesque` (display), `DM Sans` (body), and `JetBrains Mono` (SKU codes, ranks, numbers) bundled via `next/font/local` from `@fontsource-variable/*` (`OFL-1.1`).
- **Icons (`web/components/ui/Icon.tsx`):** `lucide-react` (`ISC`) wrapped with uniform `ICON_STROKE_WIDTH = 1.75`.
- **Contrast Gate (`scripts/contrast_check.ts`):** `pnpm contrast` verifies all 35 token pairs (`>= 4.5:1` text, `>= 3.0:1` UI/borders) in `make lint-web` and CI. See [ADR 0010](adr/0010-fonts-colour.md).

## 2. Swappable Data Layer (`web/lib/data/`)

All UI screens read exclusively through TanStack Query hooks (`web/lib/data/hooks.ts`) backed by the `DataProvider` interface (`web/lib/data/provider.ts`):

- `listStores()` -> `StoresResponseSchema`
- `dailyList(storeId, date?)` -> `DailyListResponseSchema` (stably ordered by `rank` asc then `sku_id` asc, capped at `<= 20` rows)
- `candidate(id)` -> `CandidateDetailSchema`
- `skuSeries(storeId, skuId, window?)` -> `SkuSeriesResponseSchema`
- `storeShelf(storeId)` -> `StoreShelfResponseSchema` (up to ~800 SKUs, flagged SKUs first, explicit `filler_source` label `"catalogue"` vs `"synthetic_filler"`)
- `impact()` -> `ImpactResponseSchema`

Every payload passes through strict Zod `.strict()` allow-list schemas (`web/lib/data/schemas.ts`) derived from `submission/R1_predictions.csv` and `server/config/schema_map.yaml`. Unknown fields are rejected at runtime.

### Selecting a Provider (`NEXT_PUBLIC_DATA_SOURCE`)

| Value                  | Provider                                            | Source                                                                                                                                                                                      | Use Case                                                        |
| ---------------------- | --------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | --------------------------------------------------------------- |
| `fixtures` _(default)_ | `FixturesDataProvider` (`web/lib/data/fixtures.ts`) | Deterministic seeded PRNG (`seed=20260903`), 4 synthetic stores, 28 days, all 4 `predicted_type` values                                                                                     | CI, Vitest, Playwright, standalone development                  |
| `demo`                 | `DemoDataProvider` (`web/lib/data/demo.ts`)         | Bundled committed static snapshot (`web/lib/data/demo-snapshot.json`, derived from `fixtures`, zero runtime network requests, zero browser storage)                                          | Offline one-command demos (`pnpm demo` / `make demo`), `/tour`  |
| `local`                | `LocalDataProvider` (`web/lib/data/local.ts`)       | Git-ignored `web/public/local-data/` built by `pnpm build:local-data` (`scripts/build_local_data.ts`) from `submission/R1_predictions.csv`, `reports/impact.json`, and optional `data/raw/` | Reviewing the 25-store R1 predictions locally without a backend |

When `NEXT_PUBLIC_DATA_SOURCE=local` fails to load its JSON files, `DataFallbackNotice` (`web/components/ui/DataFallbackNotice.tsx`) displays an alert with a one-click **Switch to demo data** button (`DataSourceContext`) instead of a blank screen. Whenever `source === "demo"` is active, `AppShell` displays the persistent **"Demo data: synthetic, offline"** banner. See [docs/RUNBOOK.md](RUNBOOK.md) for demo operations and `/tour` for the 6-step guided walkthrough.

When `NEXT_PUBLIC_DATA_SOURCE=local` and `data/raw/` is absent, `build_local_data.ts` omits raw observation series (`has_raw_series: false`) and `LocalDataProvider.skuSeries()` automatically falls back to `FixturesDataProvider.skuSeries()` with `series_source: "fixtures_fallback"` and a visible notice.

## 3. Swapping in the Real API Client Later

When the FastAPI server and OpenAPI client generation are enabled in later prompts, swap the provider without modifying any page or retail component:

1. Generate typed HTTP client functions from `docs/openapi.json` into `web/lib/api/` (for example via `openapi-typescript` + `openapi-fetch`).
2. Implement `ApiDataProvider implements DataProvider` in `web/lib/data/api.ts`, mapping `/v1/stores`, `/v1/stores/{store_id}/daily-list`, `/v1/stores/{store_id}/candidates/{candidate_id}`, `/v1/stores/{store_id}/skus/{sku_id}/series`, and `/v1/impact` responses through the existing strict Zod schemas in `web/lib/data/schemas.ts`.
3. Extend `DataSourceKindSchema` (`"fixtures" | "local" | "api"`) and `getDataProvider()` in `web/lib/data/index.ts` to return `apiProvider` when `NEXT_PUBLIC_DATA_SOURCE=api`.
4. Add Next.js `/api/*` proxy rewrites and cookie/CSRF handling at the transport layer inside `web/lib/api/` only — screen components and `useStores` / `useDailyList` hooks remain unchanged.
