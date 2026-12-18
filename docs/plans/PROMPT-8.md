# PROMPT-8 Plan: Ranking Optimiser, Decoy Control & Tie-Breaking

1. Grid-search `delist_run_days` and `min_silent_days` on `2026-06-04..2026-07-15` only (no leakage).
2. Add `unclipped_log_odds` to `FilterDayState` in `server/engine/filter.py` to remove `1.0000` saturation ties.
3. Add `delist_run_days`, `decoy_policy="demote"`, and objective parameters to `server/engine/config.py`.
4. Create `server/engine/optimise.py` with `benchmark` and `business` objectives, decoy demotion, and deterministic tie-breaks (`expected_lost_units`, `silent_days`, `sku_id`).
5. Extract features and decoy flags before top-20 selection in `server/engine/pipeline.py`, preserving ADR 0006 slot filling and tracking `decoys_in_top_20`.
6. Wire optimiser into `server/cli/submit.py` and verify causality/as-of parity (`use_target_day_promo=False`).
7. Lock thresholds, evaluate once on `2026-07-16..2026-09-02` + full dev via `evaluate.py`, and report before/after metrics.
8. Add `server/tests/property/test_optimise.py`, `docs/ENGINE.md`, `docs/adr/0007-ranking-optimiser-and-decoy-control.md`, and run all CI + local gates.
