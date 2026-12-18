"""Causal phantom stock-out detector powered by `engine.demand` (Prompt 5).

Invariants:
    - Predictions for `target_date` use strictly observations with `obs_date < target_date`.
    - Missing rows (`recorded == False`) are *no record*, never zero sales.
    - Stock-out days (`on_hand <= 0`) are never phantom evidence.
    - Emits at most `config.max_per_store_day` (default 20) items per store-day.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

import numpy as np
from numpy.typing import NDArray

from engine.config import EngineConfig
from engine.demand import ChainSignals, estimate_store_demand

BaselineConfig = EngineConfig


@dataclass(frozen=True)
class BaselineObservation:
    """One recorded store-SKU-day observation passed to the baseline engine."""

    obs_date: date
    sku_id: str
    units_sold: float | None
    on_hand: float | None
    on_promo: bool = False


@dataclass(frozen=True)
class BaselineCandidate:
    """One ranked daily candidate emitted by the detector."""

    candidate_date: date
    store_id: str
    sku_id: str
    rank: int
    score: float
    candidate_type: str
    scope_flag: str
    reason: str
    silent_days: int
    expected_daily: float
    expected_lost_units: float
    last_on_hand: float


def score_store_matrix(
    *,
    store_id: str,
    dates: list[date],
    sku_ids: list[str],
    units_sold: NDArray[np.float64],
    on_hand: NDArray[np.float64],
    recorded: NDArray[np.bool_],
    on_promo: NDArray[np.bool_] | None = None,
    store_format: str = "standard",
    chain_signals: ChainSignals | None = None,
    config: EngineConfig | None = None,
) -> list[BaselineCandidate]:
    """Score all dates for one store strictly causally using `engine.demand`.

    Args:
        store_id: Store identifier.
        dates: Sorted ascending list of calendar dates (`len == n_days`).
        sku_ids: List of SKU identifiers (`len == n_skus`).
        units_sold: Float array `(n_skus, n_days)`; `NaN` when missing/unrecorded.
        on_hand: Float array `(n_skus, n_days)`; `NaN` when missing/unrecorded.
        recorded: Boolean array `(n_skus, n_days)` indicating recorded rows.
        on_promo: Optional boolean array `(n_skus, n_days)` for promotions.
        store_format: Store format string for weekday factor estimation.
        chain_signals: Optional Pass-1 `ChainSignals` for peer shrinkage.
        config: Optional `EngineConfig`; defaults to `EngineConfig()`.
    """
    cfg = config if config is not None else EngineConfig()
    n_skus = len(sku_ids)
    n_days = len(dates)
    if n_skus == 0 or n_days == 0:
        return []

    if units_sold.shape != (n_skus, n_days) or on_hand.shape != (n_skus, n_days):
        raise ValueError("Observation array shapes must match (len(sku_ids), len(dates)).")
    if recorded.shape != (n_skus, n_days):
        raise ValueError("Recorded mask shape must match (len(sku_ids), len(dates)).")

    promo_arr = on_promo if on_promo is not None else np.zeros((n_skus, n_days), dtype=bool)
    demand_est = estimate_store_demand(
        dates=dates,
        sku_ids=sku_ids,
        store_format=store_format,
        units_sold=units_sold,
        on_hand=on_hand,
        on_promo=promo_arr,
        recorded=recorded,
        chain_signals=chain_signals,
        config=cfg,
    )

    silent_days = np.zeros(n_skus, dtype=np.int64)
    last_on_hand = np.full(n_skus, np.nan, dtype=np.float64)
    results: list[BaselineCandidate] = []

    for t, target_date in enumerate(dates):
        exp_t = demand_est.expected_demand[:, t]
        abstain_t = demand_est.abstain[:, t]

        eligible = (
            (~abstain_t)
            & (~np.isnan(exp_t))
            & (exp_t >= cfg.min_expected_daily_rate)
            & (silent_days >= cfg.min_silent_days)
            & (~np.isnan(last_on_hand))
            & (last_on_hand > 0.0)
        )
        if np.any(eligible):
            elig_idx = np.nonzero(eligible)[0]
            cand_expected = exp_t[elig_idx]
            cand_silent = silent_days[elig_idx]
            cand_stock = last_on_hand[elig_idx]
            expected_lost = cand_silent.astype(np.float64) * cand_expected
            scores = 1.0 - np.exp(-expected_lost / cfg.score_scale_units)

            scored_rows: list[tuple[float, str, int, float, float, float]] = []
            for idx_pos in range(len(elig_idx)):
                sc = float(scores[idx_pos])
                if sc < cfg.min_score_threshold:
                    continue
                k_idx = int(elig_idx[idx_pos])
                scored_rows.append(
                    (
                        sc,
                        sku_ids[k_idx],
                        int(cand_silent[idx_pos]),
                        float(cand_expected[idx_pos]),
                        float(expected_lost[idx_pos]),
                        float(cand_stock[idx_pos]),
                    )
                )

            scored_rows.sort(key=lambda item: (-item[0], item[1]))
            for rank_num, item in enumerate(scored_rows[: cfg.max_per_store_day], start=1):
                sc, sku, sil, exp_d, exp_l, stock_val = item
                reason = (
                    f"{sil} recorded silent days with {stock_val:g} units on hand; "
                    f"expected {exp_d:.2f}/day ({exp_l:.1f} expected lost units)"
                )
                results.append(
                    BaselineCandidate(
                        candidate_date=target_date,
                        store_id=store_id,
                        sku_id=sku,
                        rank=rank_num,
                        score=round(sc, 6),
                        candidate_type="phantom",
                        scope_flag="store_local",
                        reason=reason,
                        silent_days=sil,
                        expected_daily=round(exp_d, 4),
                        expected_lost_units=round(exp_l, 2),
                        last_on_hand=float(stock_val),
                    )
                )

        # Advance silent-day state using day t observations for future days (> t)
        rec_t = recorded[:, t]
        if not np.any(rec_t):
            continue

        sales_t = units_sold[:, t]
        stock_t = on_hand[:, t]
        valid_stock = (~np.isnan(stock_t)) & (stock_t > 0.0)
        is_silent_t = rec_t & valid_stock & (~np.isnan(sales_t)) & (sales_t == 0.0)
        reset_t = rec_t & (~is_silent_t)

        silent_days[is_silent_t] += 1
        silent_days[reset_t] = 0

        has_stock_val = rec_t & (~np.isnan(stock_t))
        last_on_hand[has_stock_val] = stock_t[has_stock_val]

    return results


def score_store_observations(
    *,
    store_id: str,
    observations: list[BaselineObservation],
    store_format: str = "standard",
    config: EngineConfig | None = None,
) -> list[BaselineCandidate]:
    """Convenience entrypoint scoring a list of `BaselineObservation` rows for one store."""
    if not observations:
        return []

    dates = sorted({obs.obs_date for obs in observations})
    sku_ids = sorted({obs.sku_id for obs in observations})
    date_index = {d: i for i, d in enumerate(dates)}
    sku_index = {s: i for i, s in enumerate(sku_ids)}

    n_skus = len(sku_ids)
    n_days = len(dates)
    units_sold = np.full((n_skus, n_days), np.nan, dtype=np.float64)
    on_hand = np.full((n_skus, n_days), np.nan, dtype=np.float64)
    on_promo = np.zeros((n_skus, n_days), dtype=bool)
    recorded = np.zeros((n_skus, n_days), dtype=bool)

    for obs in observations:
        k_i = sku_index[obs.sku_id]
        d_i = date_index[obs.obs_date]
        recorded[k_i, d_i] = True
        on_promo[k_i, d_i] = obs.on_promo
        if obs.units_sold is not None:
            units_sold[k_i, d_i] = obs.units_sold
        if obs.on_hand is not None:
            on_hand[k_i, d_i] = obs.on_hand

    return score_store_matrix(
        store_id=store_id,
        dates=dates,
        sku_ids=sku_ids,
        units_sold=units_sold,
        on_hand=on_hand,
        recorded=recorded,
        on_promo=on_promo,
        store_format=store_format,
        config=config,
    )
