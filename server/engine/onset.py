"""Pure causal onset change-point estimator from filter posteriors (Pillar P2, Prompt 7B)."""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date

import numpy as np
from numpy.typing import NDArray

from engine.config import EngineConfig


@dataclass(frozen=True)
class OnsetEstimate:
    """Causal onset window and expected units lost since onset (`< target_date`)."""

    onset_earliest: date | None
    onset_most_likely: date | None
    onset_latest: date | None
    onset_idx_earliest: int | None
    onset_idx_most_likely: int | None
    onset_idx_latest: int | None
    expected_lost_since_onset: float
    interval_mass: float
    posterior_weights: tuple[float, ...] = ()


def estimate_onset_interval(
    *,
    dates: Sequence[date],
    day_idx: int,
    post_hist_row: NDArray[np.float64],
    silent_hist_row: NDArray[np.int64],
    units_sold_row: NDArray[np.float64],
    recorded_row: NDArray[np.bool_],
    expected_demand_row: NDArray[np.float64],
    closed_days: NDArray[np.bool_] | None = None,
    config: EngineConfig | None = None,
) -> OnsetEstimate:
    """Estimate onset interval `[earliest, latest]` & most-likely date strictly from `< day_idx`."""
    cfg = config if config is not None else EngineConfig()
    hist_end = day_idx - 1
    if hist_end < 0 or day_idx > len(dates):
        return OnsetEstimate(
            onset_earliest=None,
            onset_most_likely=None,
            onset_latest=None,
            onset_idx_earliest=None,
            onset_idx_most_likely=None,
            onset_idx_latest=None,
            expected_lost_since_onset=0.0,
            interval_mass=0.0,
        )

    if int(silent_hist_row[hist_end]) <= 0:
        return OnsetEstimate(
            onset_earliest=None,
            onset_most_likely=None,
            onset_latest=None,
            onset_idx_earliest=None,
            onset_idx_most_likely=None,
            onset_idx_latest=None,
            expected_lost_since_onset=0.0,
            interval_mass=0.0,
        )

    max_lb = max(1, int(cfg.onset_max_lookback_days))
    run_start = hist_end
    while run_start > 0 and (hist_end - run_start + 1) < max_lb:
        if int(silent_hist_row[run_start - 1]) <= 0:
            break
        run_start -= 1

    # Step back at most onset_pre_run_padding_days across missing/closed/zero days after last sale.
    pad_limit = max(0, int(cfg.onset_pre_run_padding_days))
    search_start = run_start
    steps_back = 0
    while search_start > 0 and steps_back < pad_limit:
        prev = search_start - 1
        is_closed = bool(closed_days[prev]) if closed_days is not None else False
        u_prev = float(units_sold_row[prev])
        sold_pos = (
            bool(recorded_row[prev]) and (not is_closed) and np.isfinite(u_prev) and u_prev > 0
        )
        if sold_pos:
            break
        search_start = prev
        steps_back += 1

    span = hist_end - search_start + 1
    if span <= 0:
        return OnsetEstimate(
            onset_earliest=None,
            onset_most_likely=None,
            onset_latest=None,
            onset_idx_earliest=None,
            onset_idx_most_likely=None,
            onset_idx_latest=None,
            expected_lost_since_onset=0.0,
            interval_mass=0.0,
        )

    prev_p = (
        float(post_hist_row[search_start - 1])
        if search_start > 0 and np.isfinite(post_hist_row[search_start - 1])
        else float(cfg.filter_initial_prior)
    )
    h = min(0.5, max(1e-6, float(cfg.filter_daily_hazard)))
    log_one_minus_h = math.log(1.0 - h)
    rate_cap = max(0.0, float(cfg.onset_max_rate_penalty))
    floor = max(1e-9, float(cfg.onset_prior_floor))

    log_weights = np.empty(span, dtype=np.float64)
    cum_healthy_penalty = 0.0
    for offset in range(span):
        t = search_start + offset
        is_closed = bool(closed_days[t]) if closed_days is not None else False
        p_val = float(post_hist_row[t]) if np.isfinite(post_hist_row[t]) else prev_p
        dp = max(0.0, p_val - prev_p) if not is_closed else 0.0
        prev_p = p_val

        # Change-point prior (1 - h)^offset * h times filter increment signal,
        # penalized by healthy-zero survival for recorded zero days before t.
        prior_log = offset * log_one_minus_h + math.log(h)
        signal_log = math.log(dp + floor)
        log_weights[offset] = prior_log + signal_log - cum_healthy_penalty

        u_t = float(units_sold_row[t])
        is_zero_obs = bool(recorded_row[t]) and (not is_closed) and np.isfinite(u_t) and u_t == 0.0
        if is_zero_obs:
            lam = float(expected_demand_row[t]) if np.isfinite(expected_demand_row[t]) else 0.0
            cum_healthy_penalty += min(rate_cap, max(0.0, lam))

    max_lw = float(np.max(log_weights))
    unnorm = np.exp(log_weights - max_lw)
    total = float(np.sum(unnorm))
    if not math.isfinite(total) or total <= 0.0:
        weights = np.full(span, 1.0 / span, dtype=np.float64)
    else:
        weights = unnorm / total

    best_offset = int(np.argmax(weights))
    most_likely_idx = search_start + best_offset

    # Central credible interval [earliest, latest] covering >= 1 - 2 * alpha probability mass.
    alpha = min(0.45, max(0.0, float(cfg.onset_interval_tail_alpha)))
    cdf = np.cumsum(weights)
    earliest_off = int(np.searchsorted(cdf, alpha, side="left"))
    latest_off = int(np.searchsorted(cdf, 1.0 - alpha, side="left"))
    earliest_off = min(best_offset, max(0, earliest_off))
    latest_off = max(best_offset, min(span - 1, latest_off))

    earliest_idx = search_start + earliest_off
    latest_idx = search_start + latest_off
    mass = float(np.sum(weights[earliest_off : latest_off + 1]))

    lost_sum = 0.0
    for t in range(most_likely_idx, hist_end + 1):
        if closed_days is not None and bool(closed_days[t]):
            continue
        ed = float(expected_demand_row[t])
        if np.isfinite(ed) and ed > 0.0:
            lost_sum += ed

    return OnsetEstimate(
        onset_earliest=dates[earliest_idx],
        onset_most_likely=dates[most_likely_idx],
        onset_latest=dates[latest_idx],
        onset_idx_earliest=earliest_idx,
        onset_idx_most_likely=most_likely_idx,
        onset_idx_latest=latest_idx,
        expected_lost_since_onset=round(lost_sum, 2),
        interval_mass=round(min(1.0, max(0.0, mass)), 4),
        posterior_weights=tuple(round(float(w), 6) for w in weights.tolist()),
    )
