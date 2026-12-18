"""Central typed configuration for all detection engine layers.

Invariants:
    No magic numeric constants in engine code; all thresholds and priors live here.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class EngineConfig:
    """Single source of configuration parameters for the detection engine."""

    # Daily verification budget
    max_per_store_day: int = 20

    # Expected demand (L2)
    refit_interval_days: int = 7
    min_history_days: int = 7
    suspicious_stretch_days: int = 5
    store_shrinkage_weight: float = 7.0
    weekday_prior_weight: float = 14.0
    weekday_min_factor: float = 0.5
    weekday_max_factor: float = 2.0
    promo_prior_lift: float = 1.25
    promo_prior_weight: float = 5.0
    promo_min_lift: float = 1.0
    promo_max_lift: float = 3.0
    trend_recent_days: int = 28
    trend_prior_days: int = 56
    trend_min_factor: float = 0.75
    trend_max_factor: float = 1.35
    trend_damping: float = 0.5
    nb_default_dispersion: float = 2.0
    nb_min_dispersion: float = 0.25
    nb_max_dispersion: float = 50.0
    nb_prior_weight: float = 10.0

    # Baseline suspicion scorer (Prompt 4B / refactored Prompt 5)
    min_silent_days: int = 2
    min_expected_daily_rate: float = 0.25
    min_score_threshold: float = 0.20
    score_scale_units: float = 6.0

    # Two-state HMM suspicion filter (Prompt 6)
    filter_daily_hazard: float = 0.004
    filter_initial_prior: float = 0.005
    filter_phantom_zero_prob: float = 0.99
    filter_min_score_threshold: float = 0.25
    filter_log_odds_min: float = -12.0
    filter_log_odds_max: float = 12.0
    filter_eps: float = 1e-12

    # Evidence features & typology (Prompt 7)
    feature_recent_window_days: int = 7
    feature_baseline_window_days: int = 28
    feature_frozen_min_days: int = 5
    feature_min_sibling_skus: int = 1
    feature_min_baseline_rate: float = 0.05
    typology_min_recorded_ratio: float = 0.5
    typology_delisted_peer_max_ratio: float = 0.05
    typology_delisted_min_silent_days: int = 5
    typology_demand_drop_chain_max: float = 0.60
    typology_demand_drop_peer_max: float = 0.45
    typology_high_phantom_posterior: float = 0.85
    typology_sibling_uplift_min: float = 0.25
    reason_max_chars: int = 160

    # Official R1 data semantics, slot filling, and evaluation windows (Prompt 7R)
    closed_day_min_skus: int = 10
    official_slot_fill: bool = False
    use_target_day_promo: bool = True
    official_dev_start: str = "2026-06-04"
    official_dev_end: str = "2026-09-02"
    official_test_start: str = "2026-09-03"
    official_test_end: str = "2026-09-30"

    # Ranking optimiser, decoy control, and tie-breaking (Prompt 8)
    delist_run_days: int = 7
    decoy_policy: str = "demote"
    delist_flat_min_days: int = 5
    delist_peer_max_ratio: float = 0.30
    delist_soft_peer_ratio: float = 0.35
    delist_soft_max_penalty: float = 0.35
    optimise_objective: str = "benchmark"
    optimise_lost_units_weight: float = 1.0
    optimise_log_odds_weight: float = 0.02
    business_check_minutes: float = 1.5
    business_max_per_category: int = 5
    optimise_default_margin_inr: float = 1.0

    # Backtest & list behaviour (Prompt 9)
    repeat_policy: str = "official"  # "official" | "product"
    recheck_days: int = 7
    backtest_bootstrap_reps: int = 1000
    backtest_bootstrap_seed: int = 20260903
    backtest_holdout_start: str = "2026-08-13"
    backtest_holdout_end: str = "2026-09-02"
    backtest_store_folds: int = 5
    backtest_fold_days: int = 7

    # Gated learned re-ranker on public dev labels (Prompt 9B; adopted via store-CV gate)
    ranker: str = "learned"  # "rules" | "learned"
    learned_candidate_pool_size: int = 200
    learned_min_pool_recall: float = 0.90
    learned_seed: int = 42
    learned_cutoff_date: str = "2026-07-26"
    learned_inner_val_days: int = 14
    learned_n_estimators: int = 250
    learned_learning_rate: float = 0.05
    learned_num_leaves: int = 31
    learned_max_depth: int = 5
    learned_min_child_samples: int = 50
    learned_early_stopping_rounds: int = 25
    learned_big_jump_min_units: float = 5.0
    learned_big_jump_ratio: float = 0.5
    learned_promo_window_days: int = 14
    learned_zero_window_days: int = 60
    learned_holiday_cap_days: int = 30
    learned_type_confidence_min: float = 0.40
    learned_model_filename: str = "learned_ranker.json"

    # Rupee-impact calculator defaults & assumption bands (Prompt 10)
    impact_checks_per_store_per_year: float = 7300.0
    impact_checks_low: float = 5200.0
    impact_checks_high: float = 7300.0
    impact_minutes_per_check: float = 1.5
    impact_minutes_low: float = 1.0
    impact_minutes_high: float = 3.0
    impact_wage_per_hour_inr: float = 180.0
    impact_wage_low: float = 120.0
    impact_wage_high: float = 260.0
    impact_substitution_rate: float = 0.25
    impact_substitution_low: float = 0.10
    impact_substitution_high: float = 0.45
    impact_recovery_rate: float = 0.70
    impact_recovery_low: float = 0.50
    impact_recovery_high: float = 0.90
    impact_store_similarity_scale: float = 1.0
    impact_store_similarity_low: float = 0.80
    impact_store_similarity_high: float = 1.15
    impact_mc_simulations: int = 5000
    impact_mc_seed: int = 20260903

    # Systemic router (Pillar P1, Prompt 7A)
    # Validated strictly on pre-holdout earlier dev window (< 2026-08-13):
    # ON (share>=0.67, dur>=2d, calibrated < 2026-06-04) improved p@20 0.4233 vs 0.4218 OFF.
    systemic_router_enabled: bool = True
    systemic_share_threshold: float = 0.67
    systemic_min_duration_days: int = 2
    systemic_min_stocking_stores: int = 3
    systemic_min_affected_stores: int = 2
    systemic_high_posterior: float = 0.70
    systemic_stocking_lookback_days: int = 60

    # Onset & cause hypotheses (Pillar P2, Prompt 7B)
    onset_max_lookback_days: int = 90
    onset_pre_run_padding_days: int = 2
    onset_interval_tail_alpha: float = 0.05
    onset_prior_floor: float = 1e-3
    onset_max_rate_penalty: float = 4.0
    cause_receiving_lookback_days: int = 5
    cause_receiving_lookahead_days: int = 2
    cause_receiving_max_sales_ratio: float = 0.25
    cause_transposition_min_uplift: float = 0.15
    cause_frozen_min_days: int = 4
    cause_min_expected_lost: float = 0.5

    # Detectability & blind spots (Pillar P3, Prompt 7C)
    detectability_window_days: int = 14
    detectability_max_sim_days: int = 90
    detectability_slow_days: int = 7
    detectability_fast_cadence_days: int = 30
    detectability_slow_cadence_days: int = 14
    detectability_blind_spot_cadence_days: int = 7

    # Fix closure, recovery tracking & store health (Pillars P4 & P5, Prompt 7D)
    closure_lead_time_days: int = 3
    closure_recovery_min_fixes: int = 5
    closure_recovery_window_days: int = 14
    closure_undo_window_hours: int = 24
    closure_health_z: float = 1.96
