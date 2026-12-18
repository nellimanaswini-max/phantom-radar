"""Pure, deterministic two-state HMM suspicion filter in log-odds space."""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from typing import Any

import numpy as np
from numpy.typing import NDArray

from engine.config import EngineConfig


def _clamp_prob(prob: float, eps: float) -> float:
    return min(1.0 - eps, max(eps, prob))


def _logit_scalar(prob: float, eps: float) -> float:
    p = _clamp_prob(prob, eps)
    return math.log(p / (1.0 - p))


def _logit_vec(prob: NDArray[np.float64], eps: float) -> NDArray[np.float64]:
    p = np.clip(prob, eps, 1.0 - eps)
    return np.asarray(np.log(p / (1.0 - p)), dtype=np.float64)


def _sigmoid_vec(
    log_odds: NDArray[np.float64], lo_min: float, lo_max: float
) -> NDArray[np.float64]:
    clipped = np.clip(log_odds, lo_min, lo_max)
    return np.asarray(1.0 / (1.0 + np.exp(-clipped)), dtype=np.float64)


def _apply_hazard_steps(
    log_odds: NDArray[np.float64],
    *,
    daily_hazard: float,
    steps: int,
    lo_min: float,
    lo_max: float,
    eps: float,
) -> NDArray[np.float64]:
    """Advance healthy->phantom Markov chain by `steps` days without observation updates."""
    if steps <= 0:
        return log_odds
    cur = log_odds
    h = min(1.0 - eps, max(0.0, daily_hazard))
    for _ in range(steps):
        p_prev = _sigmoid_vec(cur, lo_min, lo_max)
        p_next = p_prev + (1.0 - p_prev) * h
        cur = np.clip(_logit_vec(p_next, eps), lo_min, lo_max)
    return cur


@dataclass
class FilterDayState:
    """Serialisable per-store HMM filter state across all SKUs on `last_date`."""

    sku_ids: tuple[str, ...]
    last_date: date | None
    log_odds: NDArray[np.float64]
    silent_days: NDArray[np.int64]
    last_expected_demand: NDArray[np.float64]
    last_on_hand: NDArray[np.float64]
    reset_log_odds: float
    unclipped_log_odds: NDArray[np.float64] | None = None
    frozen_days: NDArray[np.int64] | None = None
    replenish_gap: NDArray[np.int64] | None = None
    pre_run_rate: NDArray[np.float64] | None = None
    pre_run_count: NDArray[np.int64] | None = None
    cum_demand_lost: NDArray[np.float64] | None = None
    obs_ring: NDArray[np.float64] | None = None
    obs_ring_pos: int = 0

    def __post_init__(self) -> None:
        n_skus = len(self.sku_ids)
        if self.unclipped_log_odds is None:
            self.unclipped_log_odds = self.log_odds.copy()
        if self.frozen_days is None:
            self.frozen_days = np.zeros(n_skus, dtype=np.int64)
        if self.replenish_gap is None:
            self.replenish_gap = np.full(n_skus, -1, dtype=np.int64)
        if self.pre_run_rate is None:
            self.pre_run_rate = np.zeros(n_skus, dtype=np.float64)
        if self.pre_run_count is None:
            self.pre_run_count = np.zeros(n_skus, dtype=np.int64)
        if self.cum_demand_lost is None:
            self.cum_demand_lost = np.zeros(n_skus, dtype=np.float64)
        if self.obs_ring is None:
            win = EngineConfig().feature_baseline_window_days
            self.obs_ring = np.full((n_skus, win), np.nan, dtype=np.float64)

    def get_unclipped_log_odds(self) -> NDArray[np.float64]:
        """Return the unclipped continuous log-odds evidence vector."""
        if self.unclipped_log_odds is None:
            return self.log_odds.copy()
        return self.unclipped_log_odds

    def get_frozen_days(self) -> NDArray[np.int64]:
        """Return consecutive flat positive on-hand days vector."""
        if self.frozen_days is None:
            return np.zeros(len(self.sku_ids), dtype=np.int64)
        return self.frozen_days

    def get_replenish_gap(self) -> NDArray[np.int64]:
        """Return days since last positive on-hand increase (-1 if unseen)."""
        if self.replenish_gap is None:
            return np.full(len(self.sku_ids), -1, dtype=np.int64)
        return self.replenish_gap

    def get_pre_run_rate(self) -> NDArray[np.float64]:
        """Return frozen 28-day pre-run observed sales rate before silent run."""
        if self.pre_run_rate is None:
            return np.zeros(len(self.sku_ids), dtype=np.float64)
        return self.pre_run_rate

    def get_pre_run_count(self) -> NDArray[np.int64]:
        """Return recorded non-closed observation count in pre-run window."""
        if self.pre_run_count is None:
            return np.zeros(len(self.sku_ids), dtype=np.int64)
        return self.pre_run_count

    def get_cum_demand_lost(self) -> NDArray[np.float64]:
        """Return cumulative expected demand over the active silent run."""
        if self.cum_demand_lost is None:
            return np.zeros(len(self.sku_ids), dtype=np.float64)
        return self.cum_demand_lost

    def get_obs_ring(self) -> NDArray[np.float64]:
        """Return rolling pre-run sales circular buffer `(n_skus, window)`."""
        if self.obs_ring is None:
            win = EngineConfig().feature_baseline_window_days
            return np.full((len(self.sku_ids), win), np.nan, dtype=np.float64)
        return self.obs_ring

    def posteriors(self, config: EngineConfig | None = None) -> NDArray[np.float64]:
        """Return posterior phantom probability in (0, 1) for each SKU."""
        cfg = config if config is not None else EngineConfig()
        return _sigmoid_vec(self.log_odds, cfg.filter_log_odds_min, cfg.filter_log_odds_max)

    def copy(self) -> FilterDayState:
        """Return a deep copy of this state."""
        return FilterDayState(
            sku_ids=self.sku_ids,
            last_date=self.last_date,
            log_odds=self.log_odds.copy(),
            silent_days=self.silent_days.copy(),
            last_expected_demand=self.last_expected_demand.copy(),
            last_on_hand=self.last_on_hand.copy(),
            reset_log_odds=self.reset_log_odds,
            unclipped_log_odds=self.get_unclipped_log_odds().copy(),
            frozen_days=self.get_frozen_days().copy(),
            replenish_gap=self.get_replenish_gap().copy(),
            pre_run_rate=self.get_pre_run_rate().copy(),
            pre_run_count=self.get_pre_run_count().copy(),
            cum_demand_lost=self.get_cum_demand_lost().copy(),
            obs_ring=self.get_obs_ring().copy(),
            obs_ring_pos=self.obs_ring_pos,
        )

    def to_dict(self) -> dict[str, Any]:
        """Serialise full store state into JSON-compatible primitives."""
        unclipped = self.get_unclipped_log_odds()
        ring = self.get_obs_ring()
        return {
            "sku_ids": list(self.sku_ids),
            "last_date": self.last_date.isoformat() if self.last_date is not None else None,
            "log_odds": [float(v) for v in self.log_odds.tolist()],
            "unclipped_log_odds": [float(v) for v in unclipped.tolist()],
            "silent_days": [int(v) for v in self.silent_days.tolist()],
            "last_expected_demand": [float(v) for v in self.last_expected_demand.tolist()],
            "last_on_hand": [
                None if not math.isfinite(float(v)) else float(v)
                for v in self.last_on_hand.tolist()
            ],
            "reset_log_odds": float(self.reset_log_odds),
            "frozen_days": [int(v) for v in self.get_frozen_days().tolist()],
            "replenish_gap": [int(v) for v in self.get_replenish_gap().tolist()],
            "pre_run_rate": [float(v) for v in self.get_pre_run_rate().tolist()],
            "pre_run_count": [int(v) for v in self.get_pre_run_count().tolist()],
            "cum_demand_lost": [float(v) for v in self.get_cum_demand_lost().tolist()],
            "obs_ring": [
                [None if not math.isfinite(float(v)) else float(v) for v in row]
                for row in ring.tolist()
            ],
            "obs_ring_pos": int(self.obs_ring_pos),
        }

    @classmethod
    def from_dict(
        cls,
        payload: Mapping[str, Any],
        *,
        config: EngineConfig | None = None,
    ) -> FilterDayState:
        """Restore a `FilterDayState` previously produced by `to_dict()`."""
        cfg = config if config is not None else EngineConfig()
        raw_skus = payload["sku_ids"]
        sku_ids = tuple(str(s) for s in raw_skus)
        n_skus = len(sku_ids)
        raw_last_date = payload.get("last_date")
        last_date = date.fromisoformat(str(raw_last_date)) if raw_last_date is not None else None
        log_odds = np.asarray(payload["log_odds"], dtype=np.float64)
        raw_unclipped = payload.get("unclipped_log_odds")
        unclipped_lo = (
            np.asarray(raw_unclipped, dtype=np.float64)
            if raw_unclipped is not None
            else log_odds.copy()
        )
        silent_days = np.asarray(payload["silent_days"], dtype=np.int64)
        last_exp = np.asarray(payload["last_expected_demand"], dtype=np.float64)
        raw_oh = payload.get("last_on_hand")
        if raw_oh is None:
            last_oh = np.full(n_skus, np.nan, dtype=np.float64)
        else:
            last_oh = np.asarray(
                [np.nan if v is None else float(v) for v in raw_oh],
                dtype=np.float64,
            )
        default_reset = _logit_scalar(cfg.filter_initial_prior, cfg.filter_eps)
        reset_lo = float(payload.get("reset_log_odds", default_reset))
        frozen_days = (
            np.asarray(payload["frozen_days"], dtype=np.int64)
            if "frozen_days" in payload
            else np.zeros(n_skus, dtype=np.int64)
        )
        rep_gap = (
            np.asarray(payload["replenish_gap"], dtype=np.int64)
            if "replenish_gap" in payload
            else np.full(n_skus, -1, dtype=np.int64)
        )
        pre_rate = (
            np.asarray(payload["pre_run_rate"], dtype=np.float64)
            if "pre_run_rate" in payload
            else np.zeros(n_skus, dtype=np.float64)
        )
        pre_cnt = (
            np.asarray(payload["pre_run_count"], dtype=np.int64)
            if "pre_run_count" in payload
            else np.zeros(n_skus, dtype=np.int64)
        )
        cum_lost = (
            np.asarray(payload["cum_demand_lost"], dtype=np.float64)
            if "cum_demand_lost" in payload
            else np.zeros(n_skus, dtype=np.float64)
        )
        win = max(1, cfg.feature_baseline_window_days)
        raw_ring = payload.get("obs_ring")
        if raw_ring is None:
            obs_ring = np.full((n_skus, win), np.nan, dtype=np.float64)
        else:
            obs_ring = np.asarray(
                [[np.nan if v is None else float(v) for v in row] for row in raw_ring],
                dtype=np.float64,
            )
        obs_ring_pos = int(payload.get("obs_ring_pos", 0))
        if not (
            n_skus
            == len(log_odds)
            == len(unclipped_lo)
            == len(silent_days)
            == len(last_exp)
            == len(last_oh)
        ):
            raise ValueError("FilterDayState payload arrays must share equal length.")
        return cls(
            sku_ids=sku_ids,
            last_date=last_date,
            log_odds=log_odds,
            silent_days=silent_days,
            last_expected_demand=last_exp,
            last_on_hand=last_oh,
            reset_log_odds=reset_lo,
            unclipped_log_odds=unclipped_lo,
            frozen_days=frozen_days,
            replenish_gap=rep_gap,
            pre_run_rate=pre_rate,
            pre_run_count=pre_cnt,
            cum_demand_lost=cum_lost,
            obs_ring=obs_ring,
            obs_ring_pos=obs_ring_pos,
        )

    def to_sku_payloads(self, config: EngineConfig | None = None) -> dict[str, dict[str, Any]]:
        """Serialise per-SKU filter state payloads suitable for `filter_state` rows."""
        cfg = config if config is not None else EngineConfig()
        posts = self.posteriors(cfg)
        unclipped = self.get_unclipped_log_odds()
        frozen = self.get_frozen_days()
        rep_gap = self.get_replenish_gap()
        pre_rate = self.get_pre_run_rate()
        pre_cnt = self.get_pre_run_count()
        cum_lost = self.get_cum_demand_lost()
        ring = self.get_obs_ring()
        date_str = self.last_date.isoformat() if self.last_date is not None else None
        out: dict[str, dict[str, Any]] = {}
        for idx, sku_id in enumerate(self.sku_ids):
            oh_val = float(self.last_on_hand[idx])
            out[sku_id] = {
                "last_date": date_str,
                "log_odds": float(self.log_odds[idx]),
                "unclipped_log_odds": float(unclipped[idx]),
                "posterior_phantom": float(posts[idx]),
                "silent_days": int(self.silent_days[idx]),
                "expected_demand": float(self.last_expected_demand[idx]),
                "last_on_hand": None if not math.isfinite(oh_val) else oh_val,
                "reset_log_odds": float(self.reset_log_odds),
                "frozen_days": int(frozen[idx]),
                "replenish_gap": int(rep_gap[idx]),
                "pre_run_rate": float(pre_rate[idx]),
                "pre_run_count": int(pre_cnt[idx]),
                "cum_demand_lost": float(cum_lost[idx]),
                "obs_ring": [
                    None if not math.isfinite(float(v)) else float(v) for v in ring[idx].tolist()
                ],
                "obs_ring_pos": int(self.obs_ring_pos),
            }
        return out

    @classmethod
    def from_sku_payloads(
        cls,
        sku_ids: Sequence[str],
        payloads_by_sku: Mapping[str, Mapping[str, Any]],
        *,
        last_date: date | None,
        config: EngineConfig | None = None,
    ) -> FilterDayState:
        """Reconstruct store vector state from per-SKU persisted `filter_state` payloads."""
        cfg = config if config is not None else EngineConfig()
        base = init_filter_state(sku_ids, config=cfg)
        base_unclipped = base.get_unclipped_log_odds()
        base_frozen = base.get_frozen_days()
        base_rep_gap = base.get_replenish_gap()
        base_pre_rate = base.get_pre_run_rate()
        base_pre_cnt = base.get_pre_run_count()
        base_cum_lost = base.get_cum_demand_lost()
        base_ring = base.get_obs_ring()
        base.last_date = last_date
        for idx, sku_id in enumerate(base.sku_ids):
            item = payloads_by_sku.get(sku_id)
            if item is None:
                continue
            lo_val = float(item.get("log_odds", base.reset_log_odds))
            base.log_odds[idx] = lo_val
            base_unclipped[idx] = float(item.get("unclipped_log_odds", lo_val))
            base.silent_days[idx] = int(item.get("silent_days", 0))
            base.last_expected_demand[idx] = float(item.get("expected_demand", 0.0))
            raw_oh = item.get("last_on_hand")
            base.last_on_hand[idx] = np.nan if raw_oh is None else float(raw_oh)
            base_frozen[idx] = int(item.get("frozen_days", 0))
            base_rep_gap[idx] = int(item.get("replenish_gap", -1))
            base_pre_rate[idx] = float(item.get("pre_run_rate", 0.0))
            base_pre_cnt[idx] = int(item.get("pre_run_count", 0))
            base_cum_lost[idx] = float(item.get("cum_demand_lost", 0.0))
            raw_row = item.get("obs_ring")
            if isinstance(raw_row, Sequence) and len(raw_row) == base_ring.shape[1]:
                base_ring[idx, :] = [np.nan if v is None else float(v) for v in raw_row]
            if "obs_ring_pos" in item:
                base.obs_ring_pos = int(item["obs_ring_pos"])
        return base


@dataclass(frozen=True)
class FilterStepResult:
    """Output for a single incremental filter day update."""

    state: FilterDayState
    posterior_phantom: NDArray[np.float64]
    silent_days: NDArray[np.int64]
    eligible: NDArray[np.bool_]


@dataclass(frozen=True)
class FilterReplayResult:
    """Full trajectory returned by replaying the filter across `dates`."""

    dates: tuple[date, ...]
    sku_ids: tuple[str, ...]
    posterior_phantom: NDArray[np.float64]
    silent_days: NDArray[np.int64]
    eligible: NDArray[np.bool_]
    final_state: FilterDayState


def init_filter_state(
    sku_ids: Sequence[str],
    *,
    config: EngineConfig | None = None,
) -> FilterDayState:
    """Create initial healthy prior filter state for all SKUs in a store."""
    cfg = config if config is not None else EngineConfig()
    skus = tuple(str(s) for s in sku_ids)
    n_skus = len(skus)
    reset_lo = _logit_scalar(cfg.filter_initial_prior, cfg.filter_eps)
    reset_lo = max(cfg.filter_log_odds_min, min(cfg.filter_log_odds_max, reset_lo))
    win = max(1, cfg.feature_baseline_window_days)
    return FilterDayState(
        sku_ids=skus,
        last_date=None,
        log_odds=np.full(n_skus, reset_lo, dtype=np.float64),
        silent_days=np.zeros(n_skus, dtype=np.int64),
        last_expected_demand=np.zeros(n_skus, dtype=np.float64),
        last_on_hand=np.full(n_skus, np.nan, dtype=np.float64),
        reset_log_odds=reset_lo,
        unclipped_log_odds=np.full(n_skus, reset_lo, dtype=np.float64),
        frozen_days=np.zeros(n_skus, dtype=np.int64),
        replenish_gap=np.full(n_skus, -1, dtype=np.int64),
        pre_run_rate=np.zeros(n_skus, dtype=np.float64),
        pre_run_count=np.zeros(n_skus, dtype=np.int64),
        cum_demand_lost=np.zeros(n_skus, dtype=np.float64),
        obs_ring=np.full((n_skus, win), np.nan, dtype=np.float64),
        obs_ring_pos=0,
    )


def step_filter_day(
    state: FilterDayState,
    *,
    current_date: date,
    units_sold: NDArray[np.float64],
    on_hand: NDArray[np.float64],
    recorded: NDArray[np.bool_],
    expected_demand: NDArray[np.float64],
    dispersion: NDArray[np.float64],
    abstain: NDArray[np.bool_],
    config: EngineConfig | None = None,
    is_closed_store_day: bool | None = None,
) -> FilterStepResult:
    """Advance the HMM filter by a single calendar day for one store.

    Update rules per SKU:
    1. Transition healthy -> phantom using `config.filter_daily_hazard` in log-odds.
       If `current_date` skips over missing calendar days past `state.last_date`,
       intervening days receive hazard-only transitions.
    2. Missing/closed day (`recorded == False`, or whole store closed with 0 total sales)
       or negative sales/returns (`units_sold < 0`): hazard-only transition; never phantom evidence.
    3. Missing `on_hand` (`recorded == True`, `on_hand` NaN): causally carry forward
       `state.last_on_hand` from `< current_date` so feed outages do not halt tracking.
    4. Recorded sale (`units_sold > 0`) or genuine stock-out (`effective_on_hand <= 0`):
       resets log-odds to `reset_log_odds` and `silent_days` to 0.
    5. Recorded silent positive-stock day (`units_sold == 0` and `effective_on_hand > 0`):
       if `not abstain` and `expected_demand >= min_expected_daily_rate`, add the
       clamped non-negative NegBin log-likelihood ratio and increment `silent_days`.
    """
    cfg = config if config is not None else EngineConfig()
    n_skus = len(state.sku_ids)
    expected_shape = (n_skus,)
    for arr_name, arr in (
        ("units_sold", units_sold),
        ("on_hand", on_hand),
        ("recorded", recorded),
        ("expected_demand", expected_demand),
        ("dispersion", dispersion),
        ("abstain", abstain),
    ):
        if arr.shape != expected_shape:
            raise ValueError(f"{arr_name} shape {arr.shape} != expected {expected_shape}")

    if state.last_date is not None:
        delta_days = (current_date - state.last_date).days
        if delta_days <= 0:
            raise ValueError(
                f"current_date ({current_date}) must be strictly after "
                f"last_date ({state.last_date})"
            )
        gap_days = delta_days - 1
    else:
        gap_days = 0

    if n_skus == 0:
        empty_state = FilterDayState(
            sku_ids=state.sku_ids,
            last_date=current_date,
            log_odds=state.log_odds.copy(),
            silent_days=state.silent_days.copy(),
            last_expected_demand=state.last_expected_demand.copy(),
            last_on_hand=state.last_on_hand.copy(),
            reset_log_odds=state.reset_log_odds,
            unclipped_log_odds=state.get_unclipped_log_odds().copy(),
            frozen_days=state.get_frozen_days().copy(),
            replenish_gap=state.get_replenish_gap().copy(),
            pre_run_rate=state.get_pre_run_rate().copy(),
            pre_run_count=state.get_pre_run_count().copy(),
            cum_demand_lost=state.get_cum_demand_lost().copy(),
            obs_ring=state.get_obs_ring().copy(),
            obs_ring_pos=state.obs_ring_pos,
        )
        return FilterStepResult(
            state=empty_state,
            posterior_phantom=np.empty(0, dtype=np.float64),
            silent_days=np.empty(0, dtype=np.int64),
            eligible=np.empty(0, dtype=bool),
        )

    lo_min = cfg.filter_log_odds_min
    lo_max = cfg.filter_log_odds_max
    eps = cfg.filter_eps

    # Step 1: advance across any skipped missing days + today's daily hazard
    lo_trans = _apply_hazard_steps(
        state.log_odds,
        daily_hazard=cfg.filter_daily_hazard,
        steps=gap_days + 1,
        lo_min=lo_min,
        lo_max=lo_max,
        eps=eps,
    )

    # Step 2: evaluate recorded evidence safely without propagating NaNs
    rec = recorded.astype(bool, copy=False)
    valid_sales = rec & np.isfinite(units_sold)
    valid_stock = rec & np.isfinite(on_hand)

    # Whole-store closed day detection (causal: depends only on day t observations)
    if is_closed_store_day is not None:
        closed_today = is_closed_store_day
    else:
        closed_today = bool(
            n_skus >= cfg.closed_day_min_skus
            and int(valid_sales.sum()) >= cfg.closed_day_min_skus
            and not bool((valid_sales & (units_sold != 0.0)).any())
        )

    # Carry forward last known on_hand strictly when recorded row has NaN stock (feed outage)
    effective_on_hand = np.where(valid_stock, on_hand, np.where(rec, state.last_on_hand, np.nan))
    valid_eff_stock = rec & np.isfinite(effective_on_hand)

    if closed_today:
        has_sale = np.zeros(n_skus, dtype=bool)
        genuine_stockout = np.zeros(n_skus, dtype=bool)
        reset_mask = np.zeros(n_skus, dtype=bool)
        is_silent_pos = np.zeros(n_skus, dtype=bool)
    else:
        has_sale = valid_sales & (units_sold > 0.0)
        genuine_stockout = valid_eff_stock & (effective_on_hand <= 0.0)
        reset_mask = has_sale | genuine_stockout
        is_return = valid_sales & (units_sold < 0.0)
        is_silent_pos = (
            valid_sales
            & valid_eff_stock
            & (~reset_mask)
            & (~is_return)
            & (units_sold == 0.0)
            & (effective_on_hand > 0.0)
        )

    demand_finite = np.isfinite(expected_demand) & np.isfinite(dispersion)
    demand_ok = (
        (~abstain)
        & demand_finite
        & (expected_demand >= cfg.min_expected_daily_rate)
        & (dispersion > 0.0)
    )
    eligible_today = is_silent_pos & demand_ok

    safe_mu = np.where(eligible_today, expected_demand, 0.0)
    safe_k = np.where(eligible_today, np.maximum(dispersion, cfg.nb_min_dispersion), 1.0)
    log_p_phantom_zero = math.log(_clamp_prob(cfg.filter_phantom_zero_prob, eps))
    llr_raw = log_p_phantom_zero + safe_k * np.log1p(safe_mu / safe_k)
    llr = np.where(eligible_today, np.maximum(0.0, llr_raw), 0.0)

    prev_unclipped = state.get_unclipped_log_odds()
    lo_u_base = _apply_hazard_steps(
        np.minimum(prev_unclipped, lo_max),
        daily_hazard=cfg.filter_daily_hazard,
        steps=gap_days + 1,
        lo_min=lo_min,
        lo_max=lo_max,
        eps=eps,
    )
    lo_u_trans = np.where(prev_unclipped > lo_max, prev_unclipped, lo_u_base)

    lo_with_evidence = np.clip(lo_trans + llr, lo_min, lo_max)
    lo_next = np.where(reset_mask, state.reset_log_odds, lo_with_evidence)
    lo_next = np.nan_to_num(
        lo_next,
        nan=state.reset_log_odds,
        posinf=lo_max,
        neginf=lo_min,
    )

    lo_u_with_evidence = np.maximum(lo_min, lo_u_trans + llr)
    lo_u_next = np.where(reset_mask, state.reset_log_odds, lo_u_with_evidence)
    lo_u_next = np.where(np.isfinite(lo_u_next), lo_u_next, state.reset_log_odds)

    silent_next = np.where(
        reset_mask,
        np.int64(0),
        np.where(is_silent_pos, state.silent_days + np.int64(1), state.silent_days),
    )
    last_exp_next = np.where(
        np.isfinite(expected_demand) & (~abstain),
        expected_demand,
        state.last_expected_demand,
    )
    last_oh_next = np.where(valid_stock, on_hand, state.last_on_hand)

    # Track frozen stock and replenishment gap incrementally for parity with features.py
    prev_frozen = state.get_frozen_days()
    prev_rep_gap = state.get_replenish_gap()
    has_prev_stock = np.isfinite(state.last_on_hand)
    increased_stock = valid_eff_stock & has_prev_stock & (effective_on_hand > state.last_on_hand)
    unchanged_pos = (
        valid_eff_stock
        & has_prev_stock
        & (effective_on_hand == state.last_on_hand)
        & (effective_on_hand > 0.0)
    )
    changed_or_zero = valid_eff_stock & (~unchanged_pos)
    frozen_next = np.where(
        unchanged_pos,
        prev_frozen + np.int64(1),
        np.where(changed_or_zero, np.where(effective_on_hand > 0.0, 1, 0), prev_frozen),
    )
    rep_gap_advanced = np.where(prev_rep_gap >= 0, prev_rep_gap + gap_days + 1, -1)
    first_stock_hit = valid_eff_stock & (prev_rep_gap < 0)
    rep_gap_next = np.where(increased_stock | first_stock_hit, 0, rep_gap_advanced)

    # Maintain circular pre-run observation ring & cumulative demand lost for exact replay parity
    ring_next = state.get_obs_ring().copy()
    win_len = max(1, ring_next.shape[1])
    pos = int(state.obs_ring_pos) % win_len
    for _ in range(min(gap_days, win_len)):
        ring_next[:, pos] = np.nan
        pos = (pos + 1) % win_len

    # Capture pre-run 28d rate strictly BEFORE today when silent run begins (0 -> 1)
    prev_rate = state.get_pre_run_rate()
    prev_cnt = state.get_pre_run_count()
    valid_ring = np.isfinite(ring_next)
    ring_cnt_now = valid_ring.sum(axis=1).astype(np.int64)
    ring_sum_now = np.where(valid_ring, ring_next, 0.0).sum(axis=1)
    ring_rate_now = np.where(ring_cnt_now > 0, ring_sum_now / np.maximum(1, ring_cnt_now), 0.0)

    starting_run = is_silent_pos & (state.silent_days == 0) & (~reset_mask)
    pre_rate_next = np.where(
        reset_mask | (silent_next == 0),
        0.0,
        np.where(starting_run, ring_rate_now, prev_rate),
    )
    pre_cnt_next = np.where(
        reset_mask | (silent_next == 0),
        np.int64(0),
        np.where(starting_run, ring_cnt_now, prev_cnt),
    )

    today_obs_val = np.where(
        valid_sales & (units_sold >= 0.0) & (not closed_today),
        units_sold,
        np.nan,
    )
    ring_next[:, pos] = today_obs_val
    pos_next = (pos + 1) % win_len

    clean_exp_today = np.where(np.isfinite(expected_demand), expected_demand, 0.0)
    prev_cum_lost = state.get_cum_demand_lost()
    cum_lost_next = np.where(
        reset_mask | (silent_next == 0),
        0.0,
        np.where(is_silent_pos, prev_cum_lost + clean_exp_today, prev_cum_lost),
    )

    next_state = FilterDayState(
        sku_ids=state.sku_ids,
        last_date=current_date,
        log_odds=np.asarray(lo_next, dtype=np.float64),
        silent_days=np.asarray(silent_next, dtype=np.int64),
        last_expected_demand=np.asarray(last_exp_next, dtype=np.float64),
        last_on_hand=np.asarray(last_oh_next, dtype=np.float64),
        reset_log_odds=state.reset_log_odds,
        unclipped_log_odds=np.asarray(lo_u_next, dtype=np.float64),
        frozen_days=np.asarray(frozen_next, dtype=np.int64),
        replenish_gap=np.asarray(rep_gap_next, dtype=np.int64),
        pre_run_rate=np.asarray(pre_rate_next, dtype=np.float64),
        pre_run_count=np.asarray(pre_cnt_next, dtype=np.int64),
        cum_demand_lost=np.asarray(cum_lost_next, dtype=np.float64),
        obs_ring=ring_next,
        obs_ring_pos=pos_next,
    )
    post = _sigmoid_vec(next_state.log_odds, lo_min, lo_max)

    return FilterStepResult(
        state=next_state,
        posterior_phantom=post,
        silent_days=next_state.silent_days.copy(),
        eligible=np.asarray(eligible_today, dtype=bool),
    )


def run_filter_replay(
    *,
    dates: Sequence[date],
    sku_ids: Sequence[str],
    units_sold: NDArray[np.float64],
    on_hand: NDArray[np.float64],
    recorded: NDArray[np.bool_],
    expected_demand: NDArray[np.float64],
    dispersion: NDArray[np.float64],
    abstain: NDArray[np.bool_],
    config: EngineConfig | None = None,
    initial_state: FilterDayState | None = None,
) -> FilterReplayResult:
    """Replay the two-state HMM filter over `(n_skus, n_days)` via `step_filter_day`."""
    cfg = config if config is not None else EngineConfig()
    skus = tuple(str(s) for s in sku_ids)
    date_tuple = tuple(dates)
    n_skus = len(skus)
    n_days = len(date_tuple)

    post_hist = np.zeros((n_skus, n_days), dtype=np.float64)
    silent_hist = np.zeros((n_skus, n_days), dtype=np.int64)
    elig_hist = np.zeros((n_skus, n_days), dtype=bool)

    state = (
        initial_state.copy() if initial_state is not None else init_filter_state(skus, config=cfg)
    )

    for day_idx, current_date in enumerate(date_tuple):
        step = step_filter_day(
            state,
            current_date=current_date,
            units_sold=units_sold[:, day_idx],
            on_hand=on_hand[:, day_idx],
            recorded=recorded[:, day_idx],
            expected_demand=expected_demand[:, day_idx],
            dispersion=dispersion[:, day_idx],
            abstain=abstain[:, day_idx],
            config=cfg,
        )
        state = step.state
        post_hist[:, day_idx] = step.posterior_phantom
        silent_hist[:, day_idx] = step.silent_days
        elig_hist[:, day_idx] = step.eligible

    return FilterReplayResult(
        dates=date_tuple,
        sku_ids=skus,
        posterior_phantom=post_hist,
        silent_days=silent_hist,
        eligible=elig_hist,
        final_state=state,
    )
