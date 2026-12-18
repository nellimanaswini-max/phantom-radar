# ADR 0007: Ranking Optimiser, Decoy Control, and Unclipped Tie-Breaking

- **Status:** Accepted
- **Date:** 2026-12-17
- **Context:** Prompt 7R aligned Phantom Radar with the official R1 pack and scored `0.3649` dev `precision@20` versus the official `baseline.py` score of `0.3965`. Root-cause analysis showed two gaps: (1) delisted items (`4.86%` of flags, `967` rows labelled `delisted`) consumed top-20 slots, and (2) `filter_log_odds_max = 12.0` combined with `round(posterior, 4)` collapsed strong candidates into `1.0000` ties while `demand.py` long-horizon rates diverged from recent pre-run local demand (`rate * silent_days`).

## Decisions

1. **Unclipped Continuous Evidence & Posterior-With-Evidence Ranking (`optimise.py`, `filter.py`):**
   - `FilterDayState` now tracks `unclipped_log_odds` alongside bounded `log_odds` (serialised cleanly in `to_dict`, `from_dict`, and `filter_state` payloads).
   - `server/engine/optimise.py` defines `OBJECTIVE_REGISTRY` with `benchmark` (official export) and `business` (margin-per-minute with category diversity cap, never used for official CSV export).
   - `benchmark` ranks strictly by continuous unclipped posterior-with-evidence (`P(wrong shelf) * (1 - P(delisted)) * (1 + w_lost * expected_lost_units + w_lo * softplus(unclipped_log_odds))`), where `expected_lost_units` uses the causal pre-run 28-day observed local rate (`rate * silent_days`, falling back to `demand.py` when `< 7` pre-run days exist), tie-broken deterministically by `expected_lost_units` desc, `silent_days` desc, `sku_id` asc.
2. **Decoy Control (`decoy_policy = "demote"`):**
   - Any candidate classified `predicted_type == "delisted"` or matching the delisted decoy signature (`silent_days >= delist_run_days`, flat positive stock, zero replenishment increases, and `peer_store_sales_ratio <= delist_peer_max_ratio` when peer signals are present) is placed strictly behind all non-delisted positive-stock candidates.
   - Peer signals are checked in multi-store mode because real store-local `phantom` episodes in R1 regularly run `10..43` days with frozen stock while peer stores continue selling (`peer_store_sales_ratio ~ 1.0`), whereas `delisted` SKUs exhibit peer demand collapse (`<= 0.30` for `76.7%` of delisted dev rows vs `0.3%` of phantom rows).
3. **Out-of-Time Threshold Selection (`2026-06-04..2026-07-15` only):**
   - Evaluated `(delist_run_days in {7,10,14,21,28,35}, min_silent_days in {2,3,4,5,7})` strictly on early dev `2026-06-04..2026-07-15` (early-dev baselines: `baseline.py = 0.3713`, Prompt 7R `= 0.3365`).
   - Locked `delist_run_days = 7` and `min_silent_days = 2` (`p@20 = 0.4060`, `decoys_top20 = 0`) before a single holdout evaluation on `2026-07-16..2026-09-02` and full dev `2026-06-04..2026-09-02`.
4. **Official Slot-Filling Preserved (`ADR 0006`):**
   - Always emits 20 rows per store-day when `>= 20` positive-stock SKUs exist on `D-1`, filled strictly from the ranked list (`non-decoy primary -> non-decoy fallback -> decoy` only if `< 20` non-decoys exist).

## Consequences

- Zero `1.0000` saturation ties affect candidate ordering.
- Delisted decoys in top-20 slots drop near zero (`0` demoted decoys placed in top 20 across early dev).
- All Prompt 6 causality invariants (`< D`, incremental == replay, missing rows never raise scores, `on_hand <= 0` resets) remain verified green.
