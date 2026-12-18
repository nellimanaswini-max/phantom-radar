# PROMPT-28 Plan — Offline Demo Mode, Guided Tour & Runbook

1. Extend `DataSourceKindSchema` (`"fixtures" | "local" | "demo"`) and add `DataSourceContext` (in-memory only, zero browser storage) so `local` load failures offer a one-click switch to `demo` instead of a blank screen.
2. Generate and commit static synthetic snapshot `web/lib/data/demo-snapshot.json` from `fixturesProvider` and implement `DemoDataProvider` (`web/lib/data/demo.ts`) with zero runtime network requests.
3. Show persistent `"Demo data: synthetic, offline"` banner in `AppShell` whenever `source === "demo"` and update `StoreShellContext` / `TodayWorkspace` / `StoresPreviewPage` / `StoreTwinWorkspace` / `skeleton`.
4. Add cross-platform `scripts/demo.ts`, `pnpm demo` in `web/package.json`, and `demo` target in `Makefile` to build with `NEXT_PUBLIC_DATA_SOURCE=demo`, print the URL, and serve locally.
5. Build keyboard-operable, 390px-clean, reduced-motion-safe `/tour` route (`web/app/tour/page.tsx`) linked from landing footer (`Act8` + `AppShell` footer), not main nav, verifying static WebGL fallback.
6. Write `docs/RUNBOOK.md` and `docs/QA.md` (with file citations only, `"not verified"` for unbacked items); update `docs/FRONTEND.md`.
7. Time `pnpm demo` cold start (online and network-disabled) and record in `docs/EVIDENCE.md`.
8. Add Vitest (`demo` contract) and Playwright (`demo` offline tour, label, 390px, local-fallback) tests; run full web gate (`lint`, `typecheck`, `test`, `contrast`, `build`, `playwright`).
