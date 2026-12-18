"""Pure causal systemic router (Pillar P1): chain-wide HQ issues vs store-local lists.

All functions operate strictly on observations/states from days `< target_date`
with zero I/O, zero clocks, and zero reliance on dev truth labels.
"""

from __future__ import annotations

import math
from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from typing import Any

import numpy as np
from numpy.typing import NDArray

from engine.config import EngineConfig


@dataclass(frozen=True)
class SystemicIssueCandidate:
    """Single `(issue_date, sku_id)` systemic alert routed to HQ."""

    issue_date: date
    sku_id: str
    affected_store_ids: tuple[str, ...]
    affected_store_count: int
    stocking_store_count: int
    affected_share: float
    duration_days: int
    onset_date: date | None
    estimated_lost_units: float
    summary: str


@dataclass(frozen=True)
class SystemicRoutingResult:
    """Complete HQ systemic queue + lookup sets keyed by target date."""

    issues: tuple[SystemicIssueCandidate, ...]
    systemic_skus_by_date: dict[date, frozenset[str]]
    share_threshold_used: float
    min_duration_used: int


@dataclass(frozen=True)
class CalibratedSystemicThresholds:
    """Empirical co-movement thresholds calibrated strictly on earlier dates."""

    share_threshold: float
    min_duration_days: int
    candidate_sku_days_observed: int
    cutoff_date: date


def _stocking_matrix_before_day(
    *,
    recorded: NDArray[np.bool_],
    units_sold: NDArray[np.float64],
    on_hand: NDArray[np.float64],
    lookback_days: int,
) -> NDArray[np.bool_]:
    """Return bool `(n_skus, n_days)` indicating whether store stocks SKU `< day d`."""
    n_skus, n_days = recorded.shape
    out = np.zeros((n_skus, n_days), dtype=bool)
    if n_skus == 0 or n_days == 0:
        return out

    pos_activity = recorded & (
        (np.where(np.isfinite(on_hand), on_hand, 0.0) > 0.0)
        | (np.where(np.isfinite(units_sold), units_sold, 0.0) > 0.0)
    )
    act_int = pos_activity.astype(np.int64)
    csum = np.cumsum(act_int, axis=1)

    for d_idx in range(1, n_days):
        end_idx = d_idx - 1
        start_idx = end_idx - lookback_days
        if start_idx >= 0:
            counts = csum[:, end_idx] - csum[:, start_idx]
        else:
            counts = csum[:, end_idx]
        out[:, d_idx] = counts > 0
    return out


class SystemicSignalAccumulator:
    """Incremental store-by-store accumulator for chain-wide systemic routing (low memory)."""

    def __init__(
        self,
        *,
        dates: Sequence[date],
        sku_ids: Sequence[str],
        config: EngineConfig | None = None,
    ) -> None:
        self.dates = list(dates)
        self.sku_ids = list(sku_ids)
        self.cfg = config if config is not None else EngineConfig()
        n_skus = len(self.sku_ids)
        n_days = len(self.dates)
        self._stocking_count = np.zeros((n_skus, n_days), dtype=np.int32)
        self._high_count = np.zeros((n_skus, n_days), dtype=np.int32)
        self._lost_units_sum = np.zeros((n_skus, n_days), dtype=np.float64)
        self._affected_stores: dict[tuple[int, int], list[str]] = defaultdict(list)

    def add_store(
        self,
        *,
        store_id: str,
        recorded: NDArray[np.bool_],
        units_sold: NDArray[np.float64],
        on_hand: NDArray[np.float64],
        posterior_before_day: NDArray[np.float64],
        silent_days_before_day: NDArray[np.int64],
        last_on_hand_before_day: NDArray[np.float64],
        expected_lost_before_day: NDArray[np.float64],
        eligible_mask: NDArray[np.bool_] | None = None,
    ) -> None:
        """Accumulate causal morning (`< D`) store metrics for one store."""
        n_skus, n_days = posterior_before_day.shape
        if n_skus != len(self.sku_ids) or n_days != len(self.dates):
            raise ValueError("Store arrays shape must match SystemicSignalAccumulator dimensions.")

        stocked = _stocking_matrix_before_day(
            recorded=recorded,
            units_sold=units_sold,
            on_hand=on_hand,
            lookback_days=max(1, self.cfg.systemic_stocking_lookback_days),
        )
        oh_pos = np.isfinite(last_on_hand_before_day) & (last_on_hand_before_day > 0.0)
        high_susp = (
            stocked
            & oh_pos
            & np.isfinite(posterior_before_day)
            & (posterior_before_day >= self.cfg.systemic_high_posterior)
            & (silent_days_before_day >= self.cfg.min_silent_days)
        )
        if eligible_mask is not None:
            high_susp = high_susp & eligible_mask

        self._stocking_count += stocked.astype(np.int32)
        self._high_count += high_susp.astype(np.int32)

        safe_lost = np.where(
            high_susp & np.isfinite(expected_lost_before_day) & (expected_lost_before_day > 0.0),
            expected_lost_before_day,
            0.0,
        )
        self._lost_units_sum += safe_lost

        hit_k, hit_d = np.nonzero(high_susp)
        for k_i, d_i in zip(hit_k.tolist(), hit_d.tolist(), strict=True):
            self._affected_stores[(k_i, d_i)].append(store_id)

    def calibrate_thresholds_before(
        self,
        *,
        cutoff_date: date,
    ) -> CalibratedSystemicThresholds:
        """Learn share and duration thresholds strictly on `< cutoff_date` observations."""
        min_stock = max(2, int(self.cfg.systemic_min_stocking_stores))
        min_aff = max(2, int(self.cfg.systemic_min_affected_stores))
        early_idxs = [i for i, d in enumerate(self.dates) if d < cutoff_date]
        if not early_idxs:
            return CalibratedSystemicThresholds(
                share_threshold=self.cfg.systemic_share_threshold,
                min_duration_days=self.cfg.systemic_min_duration_days,
                candidate_sku_days_observed=0,
                cutoff_date=cutoff_date,
            )

        early_shares: list[float] = []
        active_grid = np.zeros((len(self.sku_ids), len(early_idxs)), dtype=bool)
        for col_pos, d_i in enumerate(early_idxs):
            sc = self._stocking_count[:, d_i]
            hc = self._high_count[:, d_i]
            cand_mask = (sc >= min_stock) & (hc >= min_aff)
            active_grid[:, col_pos] = cand_mask
            for k_i in np.flatnonzero(cand_mask).tolist():
                early_shares.append(float(hc[k_i]) / float(sc[k_i]))

        if not early_shares:
            return CalibratedSystemicThresholds(
                share_threshold=self.cfg.systemic_share_threshold,
                min_duration_days=self.cfg.systemic_min_duration_days,
                candidate_sku_days_observed=0,
                cutoff_date=cutoff_date,
            )

        q95 = float(np.quantile(np.array(early_shares, dtype=np.float64), 0.95))
        learned_share = min(0.85, max(0.35, round(q95, 2)))

        # Measure streak lengths exceeding learned_share strictly before cutoff_date
        streaks: list[int] = []
        for k_i in range(len(self.sku_ids)):
            cur = 0
            for d_i in early_idxs:
                sc_val = int(self._stocking_count[k_i, d_i])
                hc_val = int(self._high_count[k_i, d_i])
                sh = (hc_val / sc_val) if sc_val >= min_stock else 0.0
                if sc_val >= min_stock and hc_val >= min_aff and sh >= learned_share:
                    cur += 1
                else:
                    if cur > 0:
                        streaks.append(cur)
                    cur = 0
            if cur > 0:
                streaks.append(cur)

        if streaks:
            med_streak = round(float(np.quantile(np.array(streaks, dtype=np.float64), 0.5)))
            learned_dur = min(7, max(2, med_streak))
        else:
            learned_dur = self.cfg.systemic_min_duration_days

        return CalibratedSystemicThresholds(
            share_threshold=learned_share,
            min_duration_days=learned_dur,
            candidate_sku_days_observed=len(early_shares),
            cutoff_date=cutoff_date,
        )

    def build(
        self,
        *,
        share_threshold: float | None = None,
        min_duration_days: int | None = None,
    ) -> SystemicRoutingResult:
        """Build sorted HQ systemic issues and per-date exclusion sets."""
        eff_share = (
            float(share_threshold)
            if share_threshold is not None
            else float(self.cfg.systemic_share_threshold)
        )
        eff_dur = (
            max(1, int(min_duration_days))
            if min_duration_days is not None
            else max(1, int(self.cfg.systemic_min_duration_days))
        )
        min_stock = max(2, int(self.cfg.systemic_min_stocking_stores))
        min_aff = max(2, int(self.cfg.systemic_min_affected_stores))

        issues: list[SystemicIssueCandidate] = []
        by_date: dict[date, set[str]] = defaultdict(set)

        n_skus = len(self.sku_ids)
        n_days = len(self.dates)
        for k_i in range(n_skus):
            sku_id = self.sku_ids[k_i]
            streak = 0
            for d_i in range(n_days):
                sc_val = int(self._stocking_count[k_i, d_i])
                hc_val = int(self._high_count[k_i, d_i])
                share = (hc_val / sc_val) if sc_val > 0 else 0.0
                if sc_val >= min_stock and hc_val >= min_aff and share >= eff_share:
                    streak += 1
                else:
                    streak = 0

                if streak >= eff_dur:
                    issue_d = self.dates[d_i]
                    affected = tuple(sorted(self._affected_stores.get((k_i, d_i), ())))
                    if len(affected) < min_aff:
                        continue
                    onset_idx = max(0, d_i - streak)
                    onset_d = self.dates[onset_idx]
                    lost_total = round(float(self._lost_units_sum[k_i, d_i]), 2)
                    if not math.isfinite(lost_total):
                        lost_total = 0.0
                    pct_int = round(share * 100.0)
                    summary = (
                        f"Systemic alert: {len(affected)}/{sc_val} stocking stores "
                        f"({pct_int}%) high suspicion for {streak}d; "
                        f"~{lost_total:.1f} combined lost units"
                    )
                    issues.append(
                        SystemicIssueCandidate(
                            issue_date=issue_d,
                            sku_id=sku_id,
                            affected_store_ids=affected,
                            affected_store_count=len(affected),
                            stocking_store_count=sc_val,
                            affected_share=round(share, 4),
                            duration_days=streak,
                            onset_date=onset_d,
                            estimated_lost_units=lost_total,
                            summary=summary,
                        )
                    )
                    by_date[issue_d].add(sku_id)

        issues.sort(key=lambda it: (it.issue_date, -it.estimated_lost_units, it.sku_id))
        frozen_by_date = {d: frozenset(skus) for d, skus in by_date.items()}
        return SystemicRoutingResult(
            issues=tuple(issues),
            systemic_skus_by_date=frozen_by_date,
            share_threshold_used=eff_share,
            min_duration_used=eff_dur,
        )


def collect_store_morning_systemic_inputs(
    *,
    dates: Sequence[date],
    sku_ids: Sequence[str],
    store_format: str,
    units_sold: NDArray[np.float64],
    on_hand: NDArray[np.float64],
    recorded: NDArray[np.bool_],
    on_promo: NDArray[np.bool_] | None = None,
    chain_signals: Any | None = None,
    config: EngineConfig | None = None,
) -> tuple[
    NDArray[np.float64],
    NDArray[np.int64],
    NDArray[np.float64],
    NDArray[np.float64],
    NDArray[np.bool_],
]:
    """Compute strictly `< D` morning suspicion & lost-unit arrays for one store."""
    from engine.demand import detect_closed_store_days, estimate_store_demand
    from engine.filter import init_filter_state, step_filter_day

    cfg = config if config is not None else EngineConfig()
    date_list = list(dates)
    sku_list = list(sku_ids)
    n_skus = len(sku_list)
    n_days = len(date_list)
    promo_mat = on_promo if on_promo is not None else np.zeros((n_skus, n_days), dtype=bool)

    demand_est = estimate_store_demand(
        dates=date_list,
        sku_ids=sku_list,
        store_format=store_format,
        units_sold=units_sold,
        on_hand=on_hand,
        on_promo=promo_mat,
        recorded=recorded,
        chain_signals=chain_signals,
        config=cfg,
    )
    closed_days = detect_closed_store_days(
        units_sold=units_sold,
        recorded=recorded,
        min_skus=cfg.closed_day_min_skus,
    )

    post_before = np.zeros((n_skus, n_days), dtype=np.float64)
    silent_before = np.zeros((n_skus, n_days), dtype=np.int64)
    oh_before = np.full((n_skus, n_days), np.nan, dtype=np.float64)
    lost_before = np.zeros((n_skus, n_days), dtype=np.float64)
    eligible_before = np.zeros((n_skus, n_days), dtype=bool)

    state = init_filter_state(sku_list, config=cfg)
    for d_idx, td in enumerate(date_list):
        post_d = state.posteriors(cfg)
        sil_d = state.silent_days
        oh_d = state.last_on_hand
        exp_d = demand_est.expected_demand[:, d_idx]
        abst_d = demand_est.abstain[:, d_idx]

        has_pre = (sil_d > 0) & (state.get_pre_run_count() >= cfg.min_history_days)
        cum_dem = state.get_cum_demand_lost()
        fb_lost = np.where(np.isfinite(exp_d), exp_d, 0.0) * sil_d.astype(np.float64)
        dem_lost = np.where(cum_dem > 0.0, cum_dem, fb_lost)
        lost_d = np.where(has_pre, state.get_pre_run_rate() * sil_d.astype(np.float64), dem_lost)

        elig_d = (
            (~abst_d)
            & np.isfinite(exp_d)
            & (exp_d >= cfg.min_expected_daily_rate)
            & (sil_d >= cfg.min_silent_days)
        )

        post_before[:, d_idx] = post_d
        silent_before[:, d_idx] = sil_d
        oh_before[:, d_idx] = oh_d
        lost_before[:, d_idx] = lost_d
        eligible_before[:, d_idx] = elig_d

        step = step_filter_day(
            state,
            current_date=td,
            units_sold=units_sold[:, d_idx],
            on_hand=on_hand[:, d_idx],
            recorded=recorded[:, d_idx],
            expected_demand=exp_d,
            dispersion=demand_est.dispersion[:, d_idx],
            abstain=abst_d,
            config=cfg,
            is_closed_store_day=bool(closed_days[d_idx]),
        )
        state = step.state

    return post_before, silent_before, oh_before, lost_before, eligible_before
