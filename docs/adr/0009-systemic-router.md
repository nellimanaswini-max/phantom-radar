# ADR 0009 — Systemic Router (Pillar P1)

- **Status:** Accepted
- **Date:** 2026-12-18
- **Related Prompt:** Prompt 7A

## Context

Store-level phantom alerts can reflect chain-wide SKU anomalies (range delists, supplier shortages, warehouse outages, pricing/ERP glitches) affecting multiple stocking stores simultaneously rather than an isolated shelf problem in one store. Sending managers to physically inspect chain-wide systemic SKUs wastes daily top-20 shelf-check budget and inflates delisted decoy exposure.

## Decision

1. Implemented `server/engine/systemic.py` (`SystemicSignalAccumulator`, `collect_store_morning_systemic_inputs`, `calibrate_thresholds_before`) strictly causally using only `< target_date` observations and `< D` HMM posteriors.
2. **Stocking-store denominator:** Each SKU-day counts only stores that actually stock that SKU (observed positive sales or positive stock within the lookback window `systemic_stocking_lookback_days = 60`), requiring at least `systemic_min_stocking_stores = 3` and `systemic_min_affected_stores = 2` so a single-store issue is never classified as systemic and thin-distribution SKUs are judged only against stocking stores.
3. **Early-window threshold calibration:** Calibrated strictly before the dev label window (`< 2026-06-04`) via the 95th percentile of candidate affected shares and median streak duration -> `systemic_share_threshold = 0.67`, `systemic_min_duration_days = 2` (persisted in `EngineConfig`).
4. **HQ Routing & DB persistence:** Systemic SKUs are excluded from daily per-store top-20 store lists when `systemic_router_enabled = True` and persisted to `systemic_issues` with `affected_store_ids`, `onset_date`, and combined `estimated_lost_units` via `detect_basic`.
5. **Default Switch Decision (`systemic_router_enabled = True`):** Verified strictly on the pre-holdout earlier dev window (`2026-06-04..2026-08-12`, `< 2026-08-13`):
   - `Systemic router OFF`: `precision@20 = 0.4218 [0.3850, 0.4610]`, `row_recall = 0.4446`, `episode_recall = 0.2386`, `delisted_share = 0.0050`
   - `Systemic router ON (share >= 0.67, dur >= 2d)`: `precision@20 = 0.4233 [0.3859, 0.4618]`, `row_recall = 0.4461`, `episode_recall = 0.2395`, `delisted_share = 0.0038`
   Because ON improved pre-holdout `precision@20` (`+0.0015`), recall, and decoy suppression without touching holdout, the switch defaults to `True`.

## Consequences

- Both rule-based and learned store lists filter active chain-wide systemic SKUs before top-20 slot selection.
- `detect_basic` replaces `systemic_issues` per source (`synthetic` / `real`) deterministically on each run.
- `run_layer_ablations` reports `+ Systemic router ON` vs `- Systemic router OFF` on every backtest run.
