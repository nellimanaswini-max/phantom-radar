# Phantom Radar Detection & Ranking Engine

Pure, causal, deterministic detection pipeline under `server/engine/` (zero I/O, zero clocks, zero `server.app` imports, zero future-data leakage).

## Pipeline Layers (`< target_date D`)

1. **Expected Demand (`server/engine/demand.py`)**:
   - Two-pass store processing (`ChainSignalAccumulator` + `estimate_store_demand`) with hierarchical shrinkage toward peer stores and chain, store-format weekday factors, promotion lift (`use_target_day_promo=False` for morning R1 exports), damped trend, and NegBin dispersion.
   - Closed whole-store days (`>= closed_day_min_skus` with `units_sold == 0` across recorded SKUs) and negative returns are excluded from demand fitting.
   - Cold-start SKUs (`< min_history_days`) return `abstain=True`.
2. **Two-State HMM Suspicion Filter (`server/engine/filter.py`)**:
   - Healthy -> phantom transition with `filter_daily_hazard` in log-odds space.
   - Carries forward `last_on_hand` causally across feed outages; resets immediately on any sale (`units_sold > 0`) or genuine stock-out (`on_hand <= 0`).
   - Maintains both calibrated `log_odds` (bounded in `[-12.0, 12.0]` for posterior probabilities) and **`unclipped_log_odds`** (unbounded upward cumulative LLR evidence) so high-velocity or steady runs never saturate into `1.0000` ties.
3. **Causal Evidence Features & Typology (`server/engine/features.py`, `typology.py`, `reasons.py`)**:
   - Measures silent days, pre-run 28-day baseline lost units (`rate * silent_days`), days of cover, frozen stock duration, replenishment gap, `peer_store_sales_ratio`, `chain_wide_trend`, promo overlap, and sibling category uplift (explicitly logging any disabled feature if columns are absent).
   - Classifies into `phantom`, `misplaced` (hypothesis), `delisted_or_range` (`delisted` in official exports), `demand_drop`, `data_gap`, or `insufficient_evidence`.
4. **Ranking Optimiser & Decoy Control (`server/engine/optimise.py`)**:
   - **Objective Registry (`OBJECTIVE_REGISTRY`)**:
     - `benchmark` (official R1 export): ranks by continuous unclipped **posterior-with-evidence**:
       `expected_hit_value = P(wrong shelf) * (1 - P(delisted))`
       `continuous_score = expected_hit_value * (1 + w_lost * expected_lost_units + w_lo * softplus(unclipped_log_odds))`
       with deterministic tie-breaks: `expected_lost_units` desc -> `silent_days` desc -> `sku_id` asc.
     - `business` (product margin view, never used for official CSV export): ranks by expected margin per check minute `continuous_score * unit_margin_inr / business_check_minutes` with optional `business_max_per_category` diversity cap (identical to `benchmark` when margins are equal and category cap is unbound).
   - **Decoy Control (`decoy_policy = "demote"`)**:
     - A candidate is demoted as a delisted decoy if `predicted_type == "delisted"` OR it matches the delisted decoy signature (`silent_days >= delist_run_days`, flat positive `on_hand`, zero stock increases over the run, and—when multi-store peer signals exist—peer demand collapse `peer_store_sales_ratio <= delist_peer_max_ratio`).
     - All demoted decoys are placed strictly behind every non-delisted candidate; they fill top-20 slots only if fewer than 20 non-delisted positive-stock candidates exist.
     - Intermediate peer softness (`delist_soft_peer_ratio`) smoothly reduces `1 - P(delisted)` continuously before full demotion.
   - **Budget & Slot Filling (`ADR 0006`)**:
     - Strictly `<= 20` SKUs per store-day. Official R1 exports fill all 20 slots whenever `>= 20` SKUs have positive stock on `D-1`, strictly from the ranked list (never random items).
5. **Systemic Router (`server/engine/systemic.py`, `ADR 0009`)**:
   - Computes per-SKU stocking stores (active within `systemic_stocking_lookback_days=60`, min `3` stocking stores and `2` affected stores) and high-suspicion share/streak strictly from `< D` causal inputs.
   - Thresholds (`systemic_share_threshold=0.67`, `systemic_min_duration_days=2`) calibrated strictly before the dev window (`< 2026-06-04`) and validated pre-holdout (`2026-06-04..2026-08-12`: `+0.0015` `p@20`, delisted share `0.0050` -> `0.0038`), so `systemic_router_enabled=True` by default.
   - Demotes chain-wide SKUs out of store lists and records HQ `systemic_issues` rows (`affected_store_ids`, `onset_date`, `estimated_lost_units`).
6. **Onset Change-Point & Cause Hypotheses (`server/engine/onset.py`, `causes.py`)**:
   - Strictly causal (`< D`) onset interval `[onset_earliest, onset_latest]` and `onset_most_likely` date estimated from the HMM posterior trajectory over the active silent stretch, plus `expected_lost_since_onset`.
   - Ranked cause hypotheses (`receiving_or_putaway`, `transposition_or_misshelf`, `record_frozen`, `unexplained_loss_or_damage`) labelled explicitly as hypotheses with measured evidence; automatically disables receiving when deliveries cannot be seen and transposition when SKU category is absent.
   - Computed strictly post-ranking and persisted to `candidates` (`onset_earliest`, `onset_most_likely`, `cause_hypotheses_json`), never altering benchmark ranking or `precision@20`.
7. **Detectability & Blind-Spot Coverage (`server/engine/detectability.py`)**:
   - Simulates exact HMM hazard + NegBin zero-sale log-odds trajectories to compute `days_to_detect` (silent days required to reach `filter_min_score_threshold`), marks `is_blind_spot` when `abstain=True`, below `min_expected_daily_rate`, or `> detectability_window_days` (`14`), and recommends physical cycle-count cadences (`7d` / `14d` / `30d`).
   - Reports a 14-day **coverage statement only** (never an empirical recall or detection claim) in the backtest report and persists per-SKU-store `detectability` rows via `detect_basic`.
8. **Fix Closure, Recovery Gating & Weekly Store Health (`server/engine/closure.py`, `app/services/closure_service.py`)**:
   - On confirmed `found_phantom` verdicts, records a `stock_adjustments` row, resets per-SKU `filter_state` (saving an exact undo snapshot in the hash-chained `audit_log`), and computes `reorder_suggestions = expected_daily_demand * closure_lead_time_days` (explicit editable assumption).
   - Non-phantom verdicts never alter inventory or reset filter state; reversals within `closure_undo_window_hours` (`24h`) revert the stock adjustment and restore the pre-closure filter state without mutating append-only `verdicts`.
   - `get_recovery_report` withholds measured recovery ratios until at least `closure_recovery_min_fixes` (`5`) active fixes accumulate; `generate_weekly_store_health` writes Wilson CIs, trend deltas, cause mix, and blind-spot counts into `store_health_weekly`.
9. **Gated Learned Re-Ranker (`server/engine/learned.py`, `ADR 0008`)**:
   - Controlled by `EngineConfig.ranker` (`"rules" | "learned"`), defaulting to `"learned"` after passing the 5-fold store-grouped CV adoption gate (`+0.0598` held-out `p@20` gain over rules, all 3 formats improved).
   - Generates top-K candidate pools (starting at `200`, automatically raised to `400` because top-200 recall is `< 0.90`, achieving `0.9290` dev positive recall) strictly among SKUs with `on_hand > 0` on `D-1`.
   - Shared causal feature extractor (`build_day_candidate_features`) used identically by both `cli.train` and `cli.submit`/`run_store_pipeline`: 40 causal features computed strictly from `<= D-1` (silent run length, 7d/28d pre-run rates & ratio, on-hand level/changes, days since delivery/big jump/month start, calendar weekday/DOM, SKU & store master attributes excluding `store_id`/`sku_id`/`label_split`, 14d promo history with `use_target_day_promo=False`, holiday proximity with certainty flag, peer silent share, store silent share, 60d zero days, rule posterior & expected lost units).
   - Deterministic `lightgbm` binary ranker (`class_weight=None`, `is_unbalance=False`) + 3-class type head (`phantom`, `misplaced`, `delisted`) + out-of-fold Platt probability calibrator (`estimated hit chance (calibrated on dev stores)`).
   - All exported reasons remain generated exclusively from deterministic rule evidence templates (`build_reason`).
