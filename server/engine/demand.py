"""Pure, causal expected-demand estimator per SKU-store-day (Layer L2).

Invariants:
    - No I/O, no wall-clock access, no imports from `app`.
    - Predictions for day `t` use strictly observations from days `< t`.
    - Refits parameters every `config.refit_interval_days` days.
    - Excludes stock-out days (`on_hand <= 0`) and suspicious silent stretches from fitting.
    - Cold-start SKU-stores (`< config.min_history_days` valid days) return `abstain=True`.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

import numpy as np
from numpy.typing import NDArray

from engine.config import EngineConfig


@dataclass(frozen=True)
class ChainSignals:
    """Causal cumulative chain-wide demand signals accumulated store-by-store."""

    dates: tuple[date, ...]
    sku_ids: tuple[str, ...]
    sku_cum_sales: NDArray[np.float64]  # (n_skus, n_days) inclusive prefix sum
    sku_cum_count: NDArray[np.int64]  # (n_skus, n_days) inclusive prefix count
    format_wd_cum_sales: dict[str, NDArray[np.float64]]  # fmt -> (7, n_days)
    format_wd_cum_count: dict[str, NDArray[np.int64]]  # fmt -> (7, n_days)
    sku_obs_cum_sales: NDArray[np.float64] | None = None
    sku_obs_cum_count: NDArray[np.int64] | None = None
    chain_obs_cum_sales: NDArray[np.float64] | None = None
    chain_obs_cum_count: NDArray[np.int64] | None = None
    sku_silent_daily_count: NDArray[np.int64] | None = None
    sku_active_daily_count: NDArray[np.int64] | None = None


@dataclass(frozen=True)
class StoreDemandEstimate:
    """Expected daily demand, negative-binomial dispersion, and cold-start abstain mask."""

    expected_demand: NDArray[np.float64]  # (n_skus, n_days), NaN where abstain is True
    dispersion: NDArray[np.float64]  # (n_skus, n_days), NB shape k (> 0)
    abstain: NDArray[np.bool_]  # (n_skus, n_days), True when cold-start


def detect_closed_store_days(
    *,
    units_sold: NDArray[np.float64],
    recorded: NDArray[np.bool_],
    min_skus: int,
) -> NDArray[np.bool_]:
    """Identify closed store-days causally: all recorded SKUs sold 0 (>= `min_skus` SKUs)."""
    n_skus, n_days = units_sold.shape
    if n_days == 0 or n_skus < min_skus:
        return np.zeros(n_days, dtype=bool)
    valid_sales = recorded & (~np.isnan(units_sold))
    rec_cnt = valid_sales.sum(axis=0)
    pos_sales = (valid_sales & (units_sold != 0.0)).any(axis=0)
    return np.asarray((rec_cnt >= min_skus) & (~pos_sales), dtype=bool)


def causal_forward_fill_on_hand(
    *,
    on_hand: NDArray[np.float64],
    recorded: NDArray[np.bool_],
) -> NDArray[np.float64]:
    """Forward-fill missing `on_hand` readings causally from past valid observations (< t)."""
    n_skus, n_days = on_hand.shape
    filled = on_hand.copy()
    if n_skus == 0 or n_days == 0:
        return filled
    last_val = np.full(n_skus, np.nan, dtype=np.float64)
    for t in range(n_days):
        valid_t = recorded[:, t] & (~np.isnan(filled[:, t]))
        last_val = np.where(valid_t, filled[:, t], last_val)
        missing_t = recorded[:, t] & np.isnan(filled[:, t])
        filled[missing_t, t] = last_val[missing_t]
    return filled


def _compute_silent_runs_and_base_valid(
    *,
    units_sold: NDArray[np.float64],
    on_hand: NDArray[np.float64],
    recorded: NDArray[np.bool_],
    closed_day_min_skus: int = 10,
) -> tuple[NDArray[np.bool_], NDArray[np.int64]]:
    """Return `(base_valid, silent_run)` using only past/current day state up to each day `i`."""
    n_skus, n_days = units_sold.shape
    closed_days = detect_closed_store_days(
        units_sold=units_sold,
        recorded=recorded,
        min_skus=closed_day_min_skus,
    )
    eff_on_hand = causal_forward_fill_on_hand(on_hand=on_hand, recorded=recorded)
    in_stock = recorded & (~closed_days[None, :]) & (~np.isnan(eff_on_hand)) & (eff_on_hand > 0.0)
    nonneg_sales = (~np.isnan(units_sold)) & (units_sold >= 0.0)
    base_valid = in_stock & nonneg_sales

    silent_run = np.zeros((n_skus, n_days), dtype=np.int64)
    running = np.zeros(n_skus, dtype=np.int64)
    for t in range(n_days):
        if closed_days[t]:
            silent_run[:, t] = running
            continue
        rec_t = recorded[:, t]
        is_silent_t = base_valid[:, t] & (units_sold[:, t] == 0.0)
        reset_t = rec_t & (~is_silent_t)
        running[is_silent_t] += 1
        running[reset_t] = 0
        silent_run[:, t] = running

    return base_valid, silent_run


def _newly_excluded_stretch_heads(
    silent_run_prefix: NDArray[np.int64],
    stretch_threshold: int,
) -> NDArray[np.bool_]:
    """Identify leading days (`1 <= silent_run < S`) of stretches that reach `>= S` in `0..t-1`.

    Since all flagged days have `units_sold == 0`, only sample counts (not sales sums)
    are adjusted when excluding the entire suspicious stretch causally.
    """
    n_skus, width = silent_run_prefix.shape
    if stretch_threshold <= 1 or width == 0:
        return np.zeros((n_skus, width), dtype=bool)

    sus = silent_run_prefix >= stretch_threshold
    if not np.any(sus):
        return np.zeros((n_skus, width), dtype=bool)

    heads = np.zeros((n_skus, width), dtype=bool)
    in_zero = (silent_run_prefix > 0) & (~sus)
    # Walk at most `stretch_threshold - 1` steps backwards from any `sus` day
    propagated = sus.copy()
    for _ in range(stretch_threshold - 1):
        shifted = np.zeros((n_skus, width), dtype=bool)
        if width > 1:
            shifted[:, :-1] = propagated[:, 1:]
        step_mark = shifted & in_zero
        if not np.any(step_mark):
            break
        heads |= step_mark
        propagated = step_mark
    return heads


class ChainSignalAccumulator:
    """First-pass streaming accumulator building `ChainSignals` one store at a time."""

    def __init__(
        self,
        *,
        dates: list[date],
        sku_ids: list[str],
        config: EngineConfig | None = None,
    ) -> None:
        self._cfg = config if config is not None else EngineConfig()
        self._dates = tuple(dates)
        self._sku_ids = tuple(sku_ids)
        n_skus = len(sku_ids)
        n_days = len(dates)
        self._sku_daily_sales = np.zeros((n_skus, n_days), dtype=np.float64)
        self._sku_daily_count = np.zeros((n_skus, n_days), dtype=np.int64)
        self._sku_obs_daily_sales = np.zeros((n_skus, n_days), dtype=np.float64)
        self._sku_obs_daily_count = np.zeros((n_skus, n_days), dtype=np.int64)
        self._sku_silent_daily_count = np.zeros((n_skus, n_days), dtype=np.int64)
        self._sku_active_daily_count = np.zeros((n_skus, n_days), dtype=np.int64)
        self._format_wd_sales: dict[str, NDArray[np.float64]] = {}
        self._format_wd_count: dict[str, NDArray[np.int64]] = {}
        self._weekdays = np.array([d.weekday() for d in dates], dtype=np.int64)

    def add_store(
        self,
        *,
        store_format: str,
        units_sold: NDArray[np.float64],
        on_hand: NDArray[np.float64],
        recorded: NDArray[np.bool_],
    ) -> None:
        """Accumulate one store's valid fitting observations into chain totals."""
        if len(self._dates) == 0 or len(self._sku_ids) == 0:
            return
        base_valid, silent_run = _compute_silent_runs_and_base_valid(
            units_sold=units_sold,
            on_hand=on_hand,
            recorded=recorded,
            closed_day_min_skus=self._cfg.closed_day_min_skus,
        )
        fit_mask = base_valid & (silent_run < self._cfg.suspicious_stretch_days)
        clean_sales = np.where(fit_mask, units_sold, 0.0)
        count_int = fit_mask.astype(np.int64)
        self._sku_daily_sales += clean_sales
        self._sku_daily_count += count_int

        closed_days = detect_closed_store_days(
            units_sold=units_sold,
            recorded=recorded,
            min_skus=self._cfg.closed_day_min_skus,
        )
        obs_valid = (
            recorded & (~closed_days[None, :]) & (~np.isnan(units_sold)) & (units_sold >= 0.0)
        )
        self._sku_obs_daily_sales += np.where(obs_valid, units_sold, 0.0)
        self._sku_obs_daily_count += obs_valid.astype(np.int64)
        self._sku_silent_daily_count += (obs_valid & (units_sold == 0.0)).astype(np.int64)
        self._sku_active_daily_count += obs_valid.astype(np.int64)

        if store_format not in self._format_wd_sales:
            self._format_wd_sales[store_format] = np.zeros((7, len(self._dates)), dtype=np.float64)
            self._format_wd_count[store_format] = np.zeros((7, len(self._dates)), dtype=np.int64)

        day_sales = clean_sales.sum(axis=0)
        day_counts = count_int.sum(axis=0)
        for wd in range(7):
            wd_mask = self._weekdays == wd
            self._format_wd_sales[store_format][wd, wd_mask] += day_sales[wd_mask]
            self._format_wd_count[store_format][wd, wd_mask] += day_counts[wd_mask]

    def build(self) -> ChainSignals:
        """Finalize cumulative prefix arrays for causal `< t` lookup."""
        return ChainSignals(
            dates=self._dates,
            sku_ids=self._sku_ids,
            sku_cum_sales=np.cumsum(self._sku_daily_sales, axis=1),
            sku_cum_count=np.cumsum(self._sku_daily_count, axis=1),
            format_wd_cum_sales={
                fmt: np.cumsum(arr, axis=1) for fmt, arr in self._format_wd_sales.items()
            },
            format_wd_cum_count={
                fmt: np.cumsum(arr, axis=1) for fmt, arr in self._format_wd_count.items()
            },
            sku_obs_cum_sales=np.cumsum(self._sku_obs_daily_sales, axis=1),
            sku_obs_cum_count=np.cumsum(self._sku_obs_daily_count, axis=1),
            chain_obs_cum_sales=np.cumsum(self._sku_obs_daily_sales.sum(axis=0)),
            chain_obs_cum_count=np.cumsum(self._sku_obs_daily_count.sum(axis=0)),
            sku_silent_daily_count=self._sku_silent_daily_count,
            sku_active_daily_count=self._sku_active_daily_count,
        )


def estimate_store_demand(
    *,
    dates: list[date],
    sku_ids: list[str],
    store_format: str,
    units_sold: NDArray[np.float64],
    on_hand: NDArray[np.float64],
    on_promo: NDArray[np.bool_],
    recorded: NDArray[np.bool_],
    chain_signals: ChainSignals | None = None,
    config: EngineConfig | None = None,
) -> StoreDemandEstimate:
    """Estimate causal expected demand, NB dispersion, and abstain flags for one store.

    Refits every `config.refit_interval_days` days using strictly `< t` observations.
    """
    cfg = config if config is not None else EngineConfig()
    n_skus = len(sku_ids)
    n_days = len(dates)

    if n_skus == 0 or n_days == 0:
        return StoreDemandEstimate(
            expected_demand=np.empty((n_skus, n_days), dtype=np.float64),
            dispersion=np.empty((n_skus, n_days), dtype=np.float64),
            abstain=np.empty((n_skus, n_days), dtype=bool),
        )

    expected_out = np.full((n_skus, n_days), np.nan, dtype=np.float64)
    dispersion_out = np.full((n_skus, n_days), cfg.nb_default_dispersion, dtype=np.float64)
    abstain_out = np.ones((n_skus, n_days), dtype=bool)

    base_valid, silent_run = _compute_silent_runs_and_base_valid(
        units_sold=units_sold,
        on_hand=on_hand,
        recorded=recorded,
        closed_day_min_skus=cfg.closed_day_min_skus,
    )
    fit_mask = base_valid & (silent_run < cfg.suspicious_stretch_days)
    clean_sales = np.where(fit_mask, units_sold, 0.0)
    clean_sq = np.where(fit_mask, units_sold * units_sold, 0.0)
    fit_int = fit_mask.astype(np.int64)

    cum_sales = np.cumsum(clean_sales, axis=1)
    cum_sq = np.cumsum(clean_sq, axis=1)
    cum_count = np.cumsum(fit_int, axis=1)

    nonpromo_fit = fit_mask & (~on_promo)
    promo_fit = fit_mask & on_promo
    cum_np_sales = np.cumsum(np.where(nonpromo_fit, units_sold, 0.0), axis=1)
    cum_np_count = np.cumsum(nonpromo_fit.astype(np.int64), axis=1)
    cum_pr_sales = np.cumsum(np.where(promo_fit, units_sold, 0.0), axis=1)
    cum_pr_count = np.cumsum(promo_fit.astype(np.int64), axis=1)

    weekdays = np.array([d.weekday() for d in dates], dtype=np.int64)
    wd_cum_sales = np.zeros((n_skus, 7, n_days), dtype=np.float64)
    wd_cum_count = np.zeros((n_skus, 7, n_days), dtype=np.int64)
    for wd in range(7):
        wd_mask = weekdays == wd
        wd_sales = np.where(wd_mask[None, :], clean_sales, 0.0)
        wd_cnt = np.where(wd_mask[None, :], fit_int, 0)
        wd_cum_sales[:, wd, :] = np.cumsum(wd_sales, axis=1)
        wd_cum_count[:, wd, :] = np.cumsum(wd_cnt, axis=1)

    # Active fitted parameters carried forward between N-day refits
    refit_step = max(1, cfg.refit_interval_days)
    active_abstain = np.ones(n_skus, dtype=bool)
    active_base = np.zeros(n_skus, dtype=np.float64)
    active_wd_factors = np.ones((n_skus, 7), dtype=np.float64)
    active_promo_lift = np.full(n_skus, cfg.promo_prior_lift, dtype=np.float64)
    active_trend = np.ones(n_skus, dtype=np.float64)
    active_disp = np.full(n_skus, cfg.nb_default_dispersion, dtype=np.float64)

    for t in range(n_days):
        if t > 0 and (t % refit_step == 0 or t == cfg.min_history_days):
            hist_end = t - 1
            extra_excl = _newly_excluded_stretch_heads(
                silent_run[:, :t], cfg.suspicious_stretch_days
            )
            extra_cnt = extra_excl.sum(axis=1).astype(np.int64)
            extra_np_cnt = (extra_excl & (~on_promo[:, :t])).sum(axis=1).astype(np.int64)
            extra_pr_cnt = (extra_excl & on_promo[:, :t]).sum(axis=1).astype(np.int64)

            n_valid = np.maximum(0, cum_count[:, hist_end] - extra_cnt)
            active_abstain = n_valid < cfg.min_history_days

            # Store-wide mean across SKUs strictly < t (used as linear fallback peer)
            total_store_cnt = int(n_valid.sum())
            store_all_mean = (
                float(cum_sales[:, hist_end].sum()) / total_store_cnt
                if total_store_cnt > 0
                else 0.0
            )

            # Peer / chain SKU rate strictly < t (linear in sales, preserves scale k)
            if chain_signals is not None:
                c_sales = chain_signals.sku_cum_sales[:, hist_end]
                c_cnt = chain_signals.sku_cum_count[:, hist_end]
                peer_sales = np.maximum(0.0, c_sales - cum_sales[:, hist_end])
                peer_cnt = np.maximum(0, c_cnt - cum_count[:, hist_end])
                has_peer = peer_cnt > 0
                peer_rate = np.where(
                    has_peer,
                    peer_sales / np.maximum(peer_cnt, 1),
                    store_all_mean,
                )
            else:
                peer_rate = np.full(n_skus, store_all_mean, dtype=np.float64)

            # Non-promo base rate per SKU-store shrunk toward peer rate
            np_cnt = np.maximum(0, cum_np_count[:, hist_end] - extra_np_cnt)
            np_sales = cum_np_sales[:, hist_end]
            raw_sku_rate = np.where(
                np_cnt > 0,
                np_sales / np.maximum(np_cnt, 1),
                cum_sales[:, hist_end] / np.maximum(n_valid, 1),
            )
            eff_cnt = np.where(np_cnt > 0, np_cnt, n_valid).astype(np.float64)
            w_store = eff_cnt / (eff_cnt + cfg.store_shrinkage_weight)
            active_base = w_store * raw_sku_rate + (1.0 - w_store) * peer_rate

            # Weekday factors by store format (shrunk with SKU weekday observations)
            if chain_signals is not None and store_format in chain_signals.format_wd_cum_sales:
                fmt_sales = chain_signals.format_wd_cum_sales[store_format][:, hist_end]
                fmt_cnt = chain_signals.format_wd_cum_count[store_format][:, hist_end]
            else:
                fmt_sales = wd_cum_sales[:, :, hist_end].sum(axis=0)
                fmt_cnt = wd_cum_count[:, :, hist_end].sum(axis=0)
                for wd in range(7):
                    wd_extra = extra_excl[:, weekdays[:t] == wd].sum()
                    fmt_cnt[wd] = max(0, int(fmt_cnt[wd]) - int(wd_extra))

            fmt_total_cnt = int(fmt_cnt.sum())
            fmt_mean = float(fmt_sales.sum()) / fmt_total_cnt if fmt_total_cnt > 0 else 0.0
            if fmt_mean > 0.0:
                fmt_wd_factor = np.where(
                    fmt_cnt > 0,
                    (fmt_sales / np.maximum(fmt_cnt, 1)) / fmt_mean,
                    1.0,
                )
            else:
                fmt_wd_factor = np.ones(7, dtype=np.float64)

            for wd in range(7):
                wd_extra_sku = extra_excl[:, weekdays[:t] == wd].sum(axis=1).astype(np.float64)
                wd_c = np.maximum(
                    0.0, wd_cum_count[:, wd, hist_end].astype(np.float64) - wd_extra_sku
                )
                wd_s = wd_cum_sales[:, wd, hist_end]
                prior_wd_rate = active_base * fmt_wd_factor[wd]
                shrunk_wd_rate = (wd_s + cfg.weekday_prior_weight * prior_wd_rate) / (
                    wd_c + cfg.weekday_prior_weight
                )
                factor = np.where(
                    active_base > 0.0,
                    shrunk_wd_rate / np.maximum(active_base, 1e-12),
                    fmt_wd_factor[wd],
                )
                active_wd_factors[:, wd] = np.clip(
                    factor, cfg.weekday_min_factor, cfg.weekday_max_factor
                )

            # Promotion lift (>= 1.0, scale-invariant)
            pr_cnt = np.maximum(0, cum_pr_count[:, hist_end] - extra_pr_cnt)
            pr_sales = cum_pr_sales[:, hist_end]
            pr_rate = np.where(pr_cnt > 0, pr_sales / np.maximum(pr_cnt, 1), 0.0)
            np_rate_for_lift = np.where(np_cnt > 0, np_sales / np.maximum(np_cnt, 1), active_base)
            obs_lift = np.where(
                (pr_cnt > 0) & (np_rate_for_lift > 0.0),
                pr_rate / np.maximum(np_rate_for_lift, 1e-12),
                cfg.promo_prior_lift,
            )
            w_pr = pr_cnt.astype(np.float64) / (pr_cnt.astype(np.float64) + cfg.promo_prior_weight)
            raw_lift = w_pr * obs_lift + (1.0 - w_pr) * cfg.promo_prior_lift
            active_promo_lift = np.clip(raw_lift, cfg.promo_min_lift, cfg.promo_max_lift)

            # Slow trend: recent window vs prior window (scale-invariant)
            recent_start = max(0, t - cfg.trend_recent_days)
            prior_start = max(0, recent_start - cfg.trend_prior_days)
            if recent_start > prior_start:
                rec_extra = extra_excl[:, recent_start:t].sum(axis=1).astype(np.int64)
                pri_extra = extra_excl[:, prior_start:recent_start].sum(axis=1).astype(np.int64)
                rec_s = cum_sales[:, hist_end] - (
                    cum_sales[:, recent_start - 1] if recent_start > 0 else 0.0
                )
                rec_c = np.maximum(
                    0,
                    cum_count[:, hist_end]
                    - (cum_count[:, recent_start - 1] if recent_start > 0 else 0)
                    - rec_extra,
                )
                pri_s = cum_sales[:, recent_start - 1] - (
                    cum_sales[:, prior_start - 1] if prior_start > 0 else 0.0
                )
                pri_c = np.maximum(
                    0,
                    cum_count[:, recent_start - 1]
                    - (cum_count[:, prior_start - 1] if prior_start > 0 else 0)
                    - pri_extra,
                )
                rec_rate = np.where(rec_c > 0, rec_s / np.maximum(rec_c, 1), 0.0)
                pri_rate = np.where(pri_c > 0, pri_s / np.maximum(pri_c, 1), 0.0)
                raw_ratio = np.where(
                    (rec_c >= 3) & (pri_c >= 3) & (pri_rate > 0.0),
                    rec_rate / np.maximum(pri_rate, 1e-12),
                    1.0,
                )
                damped = 1.0 + cfg.trend_damping * (raw_ratio - 1.0)
                active_trend = np.clip(damped, cfg.trend_min_factor, cfg.trend_max_factor)
            else:
                active_trend = np.ones(n_skus, dtype=np.float64)

            # Negative-binomial dispersion k = mu^2 / max(var - mu, eps)
            mean_obs = np.where(n_valid > 0, cum_sales[:, hist_end] / np.maximum(n_valid, 1), 0.0)
            mean_sq = np.where(n_valid > 0, cum_sq[:, hist_end] / np.maximum(n_valid, 1), 0.0)
            var_obs = np.maximum(0.0, mean_sq - mean_obs * mean_obs)
            excess = var_obs - mean_obs
            est_k = np.where(
                (n_valid >= cfg.min_history_days) & (excess > 1e-6) & (mean_obs > 0.0),
                (mean_obs * mean_obs) / np.maximum(excess, 1e-9),
                cfg.nb_default_dispersion,
            )
            w_nb = n_valid.astype(np.float64) / (n_valid.astype(np.float64) + cfg.nb_prior_weight)
            shrunk_k = w_nb * est_k + (1.0 - w_nb) * cfg.nb_default_dispersion
            active_disp = np.clip(shrunk_k, cfg.nb_min_dispersion, cfg.nb_max_dispersion)

        # Predict for day t
        wd_t = weekdays[t]
        promo_active_t = on_promo[:, t] if cfg.use_target_day_promo else False
        promo_mult = np.where(promo_active_t, active_promo_lift, 1.0)
        day_expected = active_base * active_wd_factors[:, wd_t] * active_trend * promo_mult

        if t == 0:
            cur_abstain = np.ones(n_skus, dtype=bool)
        else:
            cur_abstain = active_abstain | (cum_count[:, t - 1] < cfg.min_history_days)

        abstain_out[:, t] = cur_abstain
        expected_out[:, t] = np.where(cur_abstain, np.nan, day_expected)
        dispersion_out[:, t] = active_disp

    return StoreDemandEstimate(
        expected_demand=expected_out,
        dispersion=dispersion_out,
        abstain=abstain_out,
    )
