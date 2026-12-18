# Phantom Radar — Empirical Evidence Log

Every metric reported in this repository is traced directly to a reproducible command and dataset fingerprint.

## Backtest Run — 2026-12-17T23:53:07Z (`bd9fe52`)

- **Dataset:** `R1 official synthetic pack, dev labels` (`sha256:23f05dbbad1a`, truth `sha256:8ee202a3faa6`)
- **Command:** `uv run python -m cli.backtest --split both`
- **Reports:** `backtest_bd9fe52_23f05dbbad1a.md`, `backtest_bd9fe52_23f05dbbad1a.json`
- **Current Engine Dev `precision@20` [95% cluster CI]:** `0.4327 [0.3905, 0.4738]` (row recall `0.4421`, episode recall `0.2305`, delisted `0.0038`)
- **Official Baseline (`N=7`) `precision@20` [95% CI]:** `0.3965 [0.3527, 0.4399]` (delisted `0.0520`)
- **Holdout (`2026-08-13..2026-09-02`, read #1):** `0.4690 [0.3934, 0.5432]` (delisted `0.0000`)
- **Store-Grouped 5-Fold Pooled OOS `precision@20`:** `0.4344 [0.3923, 0.4753]`

## Learned Re-Ranker Gate (Prompt 9B) — 2026-12-18T00:15:33Z

- **Dataset:** `R1 official synthetic pack, dev labels` (dev stores only, `date <= 2026-09-02`)
- **Command:** `uv run python -m cli.train`
- **Result:** ADOPTED `ranker=learned` (diff=+0.0598 >= max(0.01, half_ci=0.0563)=0.0563 and worst_format_delta=+0.0000 >= -0.01)
- **Held-Out Rules `p@20` [95% CI]:** `0.4466 [0.3949, 0.4975]`
- **Held-Out Learned `p@20` [95% CI]:** `0.5064 [0.4523, 0.5649]` (pool recall `0.9290` @ top 400)

## Rupee-Impact Estimate (Prompt 10) — 2026-12-18T00:25:49Z

- **Dataset:** `R1 official synthetic pack, dev labels` (`sha256:23f05dbbad1a`)
- **Command:** `uv run python -m cli.impact`
- **13 Dev Stores (Measured):** Gross `INR 893,109/yr`, Cost `INR 427,050/yr`, Net `INR 466,059/yr`
- **25-Store Chain (ASSUMPTION similar stores):** Gross `INR 1,717,518/yr`, Cost `INR 821,250/yr`, Net `INR 896,268/yr` (Monte-Carlo p5..p95: `INR -26,391`..`INR 1,135,694`)

## Backtest Run — 2026-12-18T05:01:22Z (`a53d9f1`)

- **Dataset:** `R1 official synthetic pack, dev labels` (`sha256:23f05dbbad1a`, truth `sha256:8ee202a3faa6`)
- **Command:** `uv run python -m cli.backtest --split both`
- **Reports:** `backtest_a53d9f1_23f05dbbad1a.md`, `backtest_a53d9f1_23f05dbbad1a.json`
- **Current Engine Dev `precision@20` [95% cluster CI]:** `0.4327 [0.3905, 0.4738]` (row recall `0.4421`, episode recall `0.2305`, delisted `0.0038`)
- **Official Baseline (`N=7`) `precision@20` [95% CI]:** `0.3965 [0.3527, 0.4399]` (delisted `0.0520`)
- **Holdout (`2026-08-13..2026-09-02`, read #1):** `0.4690 [0.3934, 0.5432]` (delisted `0.0000`)
- **Store-Grouped 5-Fold Pooled OOS `precision@20`:** `0.4344 [0.3923, 0.4753]`

## Backtest Run — 2026-12-18T05:34:19Z (`9e7d4ec`)

- **Dataset:** `R1 official synthetic pack, dev labels` (`sha256:23f05dbbad1a`, truth `sha256:8ee202a3faa6`)
- **Command:** `uv run python -m cli.backtest --split both`
- **Reports:** `backtest_9e7d4ec_23f05dbbad1a.md`, `backtest_9e7d4ec_23f05dbbad1a.json`
- **Current Engine Dev `precision@20` [95% cluster CI]:** `0.4344 [0.3925, 0.4749]` (row recall `0.4438`, episode recall `0.2322`, delisted `0.0029`)
- **Official Baseline (`N=7`) `precision@20` [95% CI]:** `0.3965 [0.3527, 0.4399]` (delisted `0.0520`)
- **Holdout (`2026-08-13..2026-09-02`, read #1):** `0.4712 [0.3947, 0.5456]` (delisted `0.0000`)
- **Store-Grouped 5-Fold Pooled OOS `precision@20`:** `0.4344 [0.3923, 0.4753]`

## 3D Engine Chunk & Route Isolation Measurement (Prompt 16) — 2026-12-18

- **Command:** `corepack pnpm build` (`Next.js 16.5.2 Turbopack`) followed by chunk inspection of `web/.next/static/chunks/*.js` and headless Chromium response tracking against `next start --hostname 127.0.0.1 --port 3000`.
- **Work-Route Three.js / Postprocessing Network Footprint:**
  - `/` (`Today Preview`, Quiet Mode parked): `13` JS chunks (`906.79 KB` raw total), **`0 KB` raw / `0 KB` gzip** of Three.js (`three`, `StageCanvas`, or `HighPostprocessing`).
  - `/stores/FX-STR-01/today` (`Today's 20`, Quiet Mode parked): `16` JS chunks (`1615.39 KB` raw total), **`0 KB` raw / `0 KB` gzip** of Three.js or postprocessing.
- **`/stage-lab` Async 3D Chunks (loaded dynamically only on active non-static routes):**
  - Core Three.js + R3F vendor chunk (`1478o6y-0_6m4.js`): **`886.04 KB` raw / `233.43 KB` gzip**
  - `StageCanvas` + `ShelfInstances` + GLSL shader chunk (`079qxerhk5s63.js`): **`21.50 KB` raw / `8.38 KB` gzip**
  - `HighPostprocessing` high-tier chunk (`06a2aiy0ysdut.js` + `2u7r3p1rlwtnj.js`): **`21.01 KB` raw / `6.53 KB` gzip** (loaded on `high` tier only)
  - Shared `Stage` coordinator + Lenis/GSAP chunk (`0qh3i9wz1yjp_.js`): **`139.21 KB` raw / `50.95 KB` gzip**
  - **Combined active 3D + postprocessing network payload on `/stage-lab`:** **`928.55 KB` raw / `248.34 KB` gzip** (`19` total route JS chunks, `1853.51 KB` raw total including app shell). _(Note: Prompt 17 subsequently moved Today Preview from `/` to `/stores` while keeping `/` as the active 3D scroll story.)_

## Landing Page Performance, Transfer Size & Frame Times (Prompt 17) — 2026-12-18

- **Environment & Device Note (RULES §F41):** Measured locally on Windows (`Node 24.21.0`, `next start` `127.0.0.1:3000`, `NEXT_PUBLIC_DATA_SOURCE=fixtures`) using Playwright headless Chromium `1259` (`chrome.exe`, software-rasterized SwiftShader WebGL) and Lighthouse CLI (`npx --yes lighthouse`). Software-GL headless frame times are pessimistic compared to hardware GPUs.
- **Lighthouse Reports (local only, not in CI):**
  - Desktop (`--preset=desktop`, `reports/perf/lighthouse-desktop.report.json` / `.html`): **Performance `98`**, **Accessibility `100`**, FCP `0.2 s`, LCP `0.2 s`, CLS `0`, TBT `120 ms`, Total Transfer `706 KB`.
  - Throttled Mobile (`reports/perf/lighthouse-mobile.report.json` / `.html`): **Performance `77`**, **Accessibility `100`**, FCP `0.8 s`, LCP `0.8 s` (`< 2.5 s` target met), CLS `0`, **TBT `1,070 ms`** (honest miss above `600 ms` interactive blocking threshold caused by main-thread Three.js/R3F boot + shader compilation under 4× simulated CPU slowdown).
- **Per-Tier Transfer Size & Scroll Frame Telemetry on `/` (CDP `Network.loadingFinished` + `__PR_STAGE_DEBUG__`):**
  - `high` tier (`1440x900` desktop): `32` resources, **`703.15 KB` transferred**, `147.2 ms` software-GL frame time (`9` frames before auto-downgrade threshold triggers on slow SwiftShader).
  - `medium` tier (`390x844` mobile coarse touch, `HighPostprocessing` skipped): `31` resources, **`700.00 KB` transferred**, `28.5 ms` software-GL frame time (`29` frames during scroll).
  - `low` tier (`390x844`, `hardwareConcurrency=2`): `31` resources, **`700.00 KB` transferred**, `19.6 ms` software-GL frame time (`37` frames during scroll).
  - `static` tier (`prefers-reduced-motion: reduce`, zero WebGL canvas): `27` resources, **`449.56 KB` transferred** (`~253 KB` lighter wire payload; `0` GPU frames).

## Store Twin 800-Instance Medium-Tier Frame Times (Prompt 18) — 2026-12-18

- **Report File:** `reports/perf/twin-frame-times.json`
- **Setup:** `/stores/FX-STR-01/twin`, `tier = "medium"` (`800` instanced shelf boxes + dotted outline + contact shadows), measured locally on Windows `win32 x64` (`Intel(R) Core(TM) Ultra 7 155H`) in Playwright Headless Chromium (`HeadlessChrome/160.0.8195.19`, SwiftShader software WebGL) while the 20 Hz uniform Top-20 pulse is active.
- **Measured Metrics (`reports/perf/twin-frame-times.json`):** `800` boxes on `medium` tier -> `71` draw calls, `21,616` triangles, `minMs: 16.7`, `medianMs: 499.9`, `p95Ms: 500`, `lastReportedFrameMs: 354` (software-GL headless SwiftShader frame times are pessimistic vs hardware GPU and trigger the live `FrameBudgetMonitor` step-down to `low` after sustained slow frames).

## Backtest Run — 2026-12-18T06:19:15Z (`5415a8d`)

- **Dataset:** `R1 official synthetic pack, dev labels` (`sha256:23f05dbbad1a`, truth `sha256:8ee202a3faa6`)
- **Command:** `uv run python -m cli.backtest --split both`
- **Reports:** `backtest_5415a8d_23f05dbbad1a.md`, `backtest_5415a8d_23f05dbbad1a.json`
- **Current Engine Dev `precision@20` [95% cluster CI]:** `0.4344 [0.3925, 0.4749]` (row recall `0.4438`, episode recall `0.2322`, delisted `0.0029`)
- **Official Baseline (`N=7`) `precision@20` [95% CI]:** `0.3965 [0.3527, 0.4399]` (delisted `0.0520`)
- **Holdout (`2026-08-13..2026-09-02`, read #1):** `0.4712 [0.3947, 0.5456]` (delisted `0.0000`)
- **Store-Grouped 5-Fold Pooled OOS `precision@20`:** `0.4344 [0.3923, 0.4753]`

## 3D Engine Chunk & Route Isolation Measurement (Prompt 16) — 2026-12-18

- **Command:** `corepack pnpm build` (`Next.js 16.5.2 Turbopack`) followed by chunk inspection of `web/.next/static/chunks/*.js` and headless Chromium response tracking against `next start --hostname 127.0.0.1 --port 3000`.
- **Work-Route Three.js / Postprocessing Network Footprint:**
  - `/` (`Today Preview`, Quiet Mode parked): `13` JS chunks (`906.79 KB` raw total), **`0 KB` raw / `0 KB` gzip** of Three.js (`three`, `StageCanvas`, or `HighPostprocessing`).
  - `/stores/FX-STR-01/today` (`Today's 20`, Quiet Mode parked): `16` JS chunks (`1615.39 KB` raw total), **`0 KB` raw / `0 KB` gzip** of Three.js or postprocessing.
- **`/stage-lab` Async 3D Chunks (loaded dynamically only on active non-static routes):**
  - Core Three.js + R3F vendor chunk (`1478o6y-0_6m4.js`): **`886.04 KB` raw / `233.43 KB` gzip**
  - `StageCanvas` + `ShelfInstances` + GLSL shader chunk (`079qxerhk5s63.js`): **`21.50 KB` raw / `8.38 KB` gzip**
  - `HighPostprocessing` high-tier chunk (`06a2aiy0ysdut.js` + `2u7r3p1rlwtnj.js`): **`21.01 KB` raw / `6.53 KB` gzip** (loaded on `high` tier only)
  - Shared `Stage` coordinator + Lenis/GSAP chunk (`0qh3i9wz1yjp_.js`): **`139.21 KB` raw / `50.95 KB` gzip**
  - **Combined active 3D + postprocessing network payload on `/stage-lab`:** **`928.55 KB` raw / `248.34 KB` gzip** (`19` total route JS chunks, `1853.51 KB` raw total including app shell). _(Note: Prompt 17 subsequently moved Today Preview from `/` to `/stores` while keeping `/` as the active 3D scroll story.)_

## Landing Page Performance, Transfer Size & Frame Times (Prompt 17) — 2026-12-18

- **Environment & Device Note (RULES §F41):** Measured locally on Windows (`Node 24.21.0`, `next start` `127.0.0.1:3000`, `NEXT_PUBLIC_DATA_SOURCE=fixtures`) using Playwright headless Chromium `1259` (`chrome.exe`, software-rasterized SwiftShader WebGL) and Lighthouse CLI (`npx --yes lighthouse`). Software-GL headless frame times are pessimistic compared to hardware GPUs.
- **Lighthouse Reports (local only, not in CI):**
  - Desktop (`--preset=desktop`, `reports/perf/lighthouse-desktop.report.json` / `.html`): **Performance `98`**, **Accessibility `100`**, FCP `0.2 s`, LCP `0.2 s`, CLS `0`, TBT `120 ms`, Total Transfer `706 KB`.
  - Throttled Mobile (`reports/perf/lighthouse-mobile.report.json` / `.html`): **Performance `77`**, **Accessibility `100`**, FCP `0.8 s`, LCP `0.8 s` (`< 2.5 s` target met), CLS `0`, **TBT `1,070 ms`** (honest miss above `600 ms` interactive blocking threshold caused by main-thread Three.js/R3F boot + shader compilation under 4× simulated CPU slowdown).
- **Per-Tier Transfer Size & Scroll Frame Telemetry on `/` (CDP `Network.loadingFinished` + `__PR_STAGE_DEBUG__`):**
  - `high` tier (`1440x900` desktop): `32` resources, **`703.15 KB` transferred**, `147.2 ms` software-GL frame time (`9` frames before auto-downgrade threshold triggers on slow SwiftShader).
  - `medium` tier (`390x844` mobile coarse touch, `HighPostprocessing` skipped): `31` resources, **`700.00 KB` transferred**, `28.5 ms` software-GL frame time (`29` frames during scroll).
  - `low` tier (`390x844`, `hardwareConcurrency=2`): `31` resources, **`700.00 KB` transferred**, `19.6 ms` software-GL frame time (`37` frames during scroll).
  - `static` tier (`prefers-reduced-motion: reduce`, zero WebGL canvas): `27` resources, **`449.56 KB` transferred** (`~253 KB` lighter wire payload; `0` GPU frames).

## Store Twin 800-Instance Medium-Tier Frame Times (Prompt 18) — 2026-12-18

- **Report File:** `reports/perf/twin-frame-times.json`
- **Setup:** `/stores/FX-STR-01/twin`, `tier = "medium"` (`800` instanced shelf boxes + dotted outline + contact shadows), measured locally on Windows `win32 x64` (`Intel(R) Core(TM) Ultra 7 155H`) in Playwright Headless Chromium (`HeadlessChrome/160.0.8195.19`, SwiftShader software WebGL) while the 20 Hz uniform Top-20 pulse is active.
- **Measured Metrics (`reports/perf/twin-frame-times.json`):** `800` boxes on `medium` tier -> `71` draw calls, `21,616` triangles, `minMs: 16.7`, `medianMs: 499.9`, `p95Ms: 500`, `lastReportedFrameMs: 354` (software-GL headless SwiftShader frame times are pessimistic vs hardware GPU and trigger the live `FrameBudgetMonitor` step-down to `low` after sustained slow frames).
