"""Pure detectability, blind-spot, and cycle-count cadence calculations (Pillar P3, Prompt 7C)."""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray

from engine.config import EngineConfig


@dataclass(frozen=True)
class DetectabilityAssessment:
    """Detectability and sampling cadence metrics for one SKU-store pair."""

    store_id: str
    sku_id: str
    expected_daily_demand: float
    dispersion: float
    abstain: bool
    days_to_detect: int | None
    is_blind_spot: bool
    cycle_count_cadence_days: int


@dataclass(frozen=True)
class DetectabilityCoverage:
    """Aggregate coverage statistic (strictly coverage capability, never an empirical claim)."""

    total_pairs: int
    detectable_within_window: int
    coverage_share: float
    blind_spot_count: int
    blind_spot_share: float
    window_days: int
    median_days_to_detect: float | None
    statement: str


def _clamp_prob(prob: float, eps: float) -> float:
    return min(1.0 - eps, max(eps, prob))


def _logit(prob: float, eps: float) -> float:
    p = _clamp_prob(prob, eps)
    return math.log(p / (1.0 - p))


def _sigmoid(log_odds: float, lo_min: float, lo_max: float) -> float:
    clipped = min(lo_max, max(lo_min, log_odds))
    return 1.0 / (1.0 + math.exp(-clipped))


def compute_days_to_detect(
    *,
    expected_daily_demand: float,
    dispersion: float | None = None,
    abstain: bool = False,
    config: EngineConfig | None = None,
) -> int | None:
    """Return minimum recorded silent days for the filter score to reach the listing floor.

    Uses the exact log-odds Markov hazard and NegBin zero-sale likelihood ratio from
    `engine.filter.step_filter_day`, starting cleanly from `filter_initial_prior`.
    Returns `None` when the SKU-store abstains or cannot reach the listing floor within
    `detectability_max_sim_days`.
    """
    cfg = config if config is not None else EngineConfig()
    if abstain or not math.isfinite(expected_daily_demand):
        return None
    mu = float(expected_daily_demand)
    if mu < cfg.min_expected_daily_rate:
        return None

    k_raw = float(dispersion) if dispersion is not None else cfg.nb_default_dispersion
    if not math.isfinite(k_raw) or k_raw <= 0.0:
        k_val = cfg.nb_min_dispersion
    else:
        k_val = max(cfg.nb_min_dispersion, k_raw)

    eps = cfg.filter_eps
    lo_min = cfg.filter_log_odds_min
    lo_max = cfg.filter_log_odds_max
    h = min(1.0 - eps, max(0.0, cfg.filter_daily_hazard))
    log_p_phantom_zero = math.log(_clamp_prob(cfg.filter_phantom_zero_prob, eps))
    llr = max(0.0, log_p_phantom_zero + k_val * math.log1p(mu / k_val))

    lo = _logit(cfg.filter_initial_prior, eps)
    max_days = max(1, int(cfg.detectability_max_sim_days))
    min_silent = max(1, int(cfg.min_silent_days))
    floor = float(cfg.filter_min_score_threshold)

    for day in range(1, max_days + 1):
        p_prev = _sigmoid(lo, lo_min, lo_max)
        p_trans = p_prev + (1.0 - p_prev) * h
        lo_trans = min(lo_max, max(lo_min, _logit(p_trans, eps)))
        lo = min(lo_max, max(lo_min, lo_trans + llr))
        p_after = _sigmoid(lo, lo_min, lo_max)
        if day >= min_silent and p_after >= floor:
            return day
    return None


def assess_sku_store_detectability(
    *,
    store_id: str,
    sku_id: str,
    expected_daily_demand: float,
    dispersion: float | None = None,
    abstain: bool = False,
    config: EngineConfig | None = None,
) -> DetectabilityAssessment:
    """Assess days-to-detect, blind-spot status, and cycle-count cadence for one SKU-store."""
    cfg = config if config is not None else EngineConfig()
    safe_mu = (
        max(0.0, float(expected_daily_demand))
        if (not abstain and math.isfinite(expected_daily_demand))
        else 0.0
    )
    k_val = (
        max(cfg.nb_min_dispersion, float(dispersion))
        if dispersion is not None and math.isfinite(dispersion) and dispersion > 0.0
        else cfg.nb_default_dispersion
    )
    days = compute_days_to_detect(
        expected_daily_demand=safe_mu,
        dispersion=k_val,
        abstain=abstain,
        config=cfg,
    )
    window = max(1, int(cfg.detectability_window_days))
    is_blind = days is None or days > window
    if is_blind or days is None:
        cadence = int(cfg.detectability_blind_spot_cadence_days)
    elif days > max(1, int(cfg.detectability_slow_days)):
        cadence = int(cfg.detectability_slow_cadence_days)
    else:
        cadence = int(cfg.detectability_fast_cadence_days)

    return DetectabilityAssessment(
        store_id=store_id,
        sku_id=sku_id,
        expected_daily_demand=round(safe_mu, 6),
        dispersion=round(k_val, 6),
        abstain=bool(abstain),
        days_to_detect=days,
        is_blind_spot=is_blind,
        cycle_count_cadence_days=cadence,
    )


def assess_store_detectability(
    *,
    store_id: str,
    sku_ids: Sequence[str],
    expected_daily_demand: NDArray[np.float64] | Sequence[float],
    dispersion: NDArray[np.float64] | Sequence[float] | None = None,
    abstain: NDArray[np.bool_] | Sequence[bool] | None = None,
    config: EngineConfig | None = None,
) -> list[DetectabilityAssessment]:
    """Assess detectability for every SKU in one store given pre-target expected demand."""
    cfg = config if config is not None else EngineConfig()
    n_skus = len(sku_ids)
    if len(expected_daily_demand) != n_skus:
        raise ValueError("expected_daily_demand length must match sku_ids length.")
    if dispersion is not None and len(dispersion) != n_skus:
        raise ValueError("dispersion length must match sku_ids length.")
    if abstain is not None and len(abstain) != n_skus:
        raise ValueError("abstain length must match sku_ids length.")

    out: list[DetectabilityAssessment] = []
    for idx, kid in enumerate(sku_ids):
        mu_val = float(expected_daily_demand[idx])
        k_val = float(dispersion[idx]) if dispersion is not None else cfg.nb_default_dispersion
        abs_val = bool(abstain[idx]) if abstain is not None else False
        out.append(
            assess_sku_store_detectability(
                store_id=store_id,
                sku_id=str(kid),
                expected_daily_demand=mu_val,
                dispersion=k_val,
                abstain=abs_val,
                config=cfg,
            )
        )
    return out


def summarize_detectability_coverage(
    assessments: Sequence[DetectabilityAssessment],
    *,
    config: EngineConfig | None = None,
) -> DetectabilityCoverage:
    """Compute share of SKU-store pairs theoretically reachable within `window_days`."""
    cfg = config if config is not None else EngineConfig()
    window = max(1, int(cfg.detectability_window_days))
    total = len(assessments)
    if total == 0:
        return DetectabilityCoverage(
            total_pairs=0,
            detectable_within_window=0,
            coverage_share=0.0,
            blind_spot_count=0,
            blind_spot_share=0.0,
            window_days=window,
            median_days_to_detect=None,
            statement=(
                f"Coverage only (not an empirical detection claim): 0/0 (0.0%) SKU-store pairs "
                f"can reach the listing floor within {window} silent days."
            ),
        )

    detectable_days = [
        a.days_to_detect
        for a in assessments
        if a.days_to_detect is not None and a.days_to_detect <= window
    ]
    n_det = len(detectable_days)
    n_blind = sum(1 for a in assessments if a.is_blind_spot)
    all_days = [float(a.days_to_detect) for a in assessments if a.days_to_detect is not None]
    med_days = (
        round(float(np.median(np.asarray(all_days, dtype=np.float64))), 2) if all_days else None
    )
    cov_share = n_det / total
    blind_share = n_blind / total

    stmt = (
        f"Coverage only (not an empirical detection claim): {n_det}/{total} "
        f"({cov_share:.1%}) SKU-store pairs can mathematically reach the listing floor "
        f"within {window} silent days; {n_blind} blind-spot pair(s) require cycle counting."
    )
    return DetectabilityCoverage(
        total_pairs=total,
        detectable_within_window=n_det,
        coverage_share=round(cov_share, 6),
        blind_spot_count=n_blind,
        blind_spot_share=round(blind_share, 6),
        window_days=window,
        median_days_to_detect=med_days,
        statement=stmt,
    )
