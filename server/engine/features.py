"""Pure causal registry of L4 evidence features (disabled and logged if inputs missing)."""

from __future__ import annotations

import logging
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from typing import Any

import numpy as np
from numpy.typing import NDArray

from engine.config import EngineConfig
from engine.demand import ChainSignals, causal_forward_fill_on_hand, detect_closed_store_days

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class FeatureSpec:
    """Metadata describing a registered evidence feature."""

    name: str
    required_inputs: tuple[str, ...]
    unit: str
    description: str


FEATURE_REGISTRY: dict[str, FeatureSpec] = {
    "days_silent_recorded": FeatureSpec(
        name="days_silent_recorded",
        required_inputs=("units_sold", "recorded"),
        unit="days",
        description="Consecutive recorded silent days prior to target_date.",
    ),
    "expected_lost_units": FeatureSpec(
        name="expected_lost_units",
        required_inputs=("expected_demand", "units_sold", "recorded"),
        unit="units",
        description="Cumulative expected units lost over active silent stretch.",
    ),
    "days_of_cover": FeatureSpec(
        name="days_of_cover",
        required_inputs=("on_hand", "expected_demand"),
        unit="days",
        description="Recorded on-hand stock divided by expected daily demand.",
    ),
    "peer_store_sales_ratio": FeatureSpec(
        name="peer_store_sales_ratio",
        required_inputs=("chain_signals", "units_sold", "recorded"),
        unit="ratio",
        description="Peer-store recent SKU rate divided by peer-store prior baseline rate.",
    ),
    "chain_wide_trend": FeatureSpec(
        name="chain_wide_trend",
        required_inputs=("chain_signals",),
        unit="ratio",
        description="Chain-wide recent all-SKU rate divided by chain-wide prior baseline rate.",
    ),
    "frozen_stock": FeatureSpec(
        name="frozen_stock",
        required_inputs=("on_hand", "recorded"),
        unit="flag",
        description="True when recorded positive on-hand stock stayed unchanged for >= N days.",
    ),
    "replenishment_gap": FeatureSpec(
        name="replenishment_gap",
        required_inputs=("on_hand", "recorded"),
        unit="days",
        description="Days elapsed since the last observed positive stock increase (< target_date).",
    ),
    "promotion_overlap": FeatureSpec(
        name="promotion_overlap",
        required_inputs=("on_promo", "recorded"),
        unit="ratio",
        description="Share of days in the silent run marked on promotion.",
    ),
    "sibling_substitute_uplift": FeatureSpec(
        name="sibling_substitute_uplift",
        required_inputs=("category", "units_sold", "recorded"),
        unit="ratio",
        description="Relative uplift of other SKUs in the same category at this store.",
    ),
}


@dataclass(frozen=True)
class EvidenceFeatureResult:
    """Measured features plus explicitly disabled features for one SKU-store-day."""

    values: dict[str, Any]
    disabled_features: dict[str, str]


@dataclass(frozen=True)
class StoreFeatureContext:
    """Precomputed causal (< t) arrays enabling O(1) candidate feature extraction per store."""

    sku_ids: tuple[str, ...]
    dates: tuple[date, ...]
    n_skus: int
    n_days: int
    has_on_hand: bool
    has_on_promo: bool
    has_chain_signals: bool
    has_category_column: bool
    disabled_by_column: dict[str, str]
    store_obs_cum_sales: NDArray[np.float64]
    store_obs_cum_count: NDArray[np.int64]
    rec_cum: NDArray[np.int64]
    promo_cum: NDArray[np.int64] | None
    frozen_run_hist: NDArray[np.int64] | None
    replenish_gap_hist: NDArray[np.int64] | None
    chain_signals: ChainSignals | None
    sku_categories: tuple[str | None, ...]
    cat_cum_sales: dict[str, NDArray[np.float64]]
    cat_cum_count: dict[str, NDArray[np.int64]]
    cat_sku_counts: dict[str, int]
    config: EngineConfig


def _check_missing_inputs(
    *,
    has_on_hand: bool,
    has_on_promo: bool,
    has_chain_signals: bool,
    has_category_column: bool,
    log_disabled: bool,
) -> dict[str, str]:
    available = {
        "units_sold": True,
        "recorded": True,
        "expected_demand": True,
        "on_hand": has_on_hand,
        "on_promo": has_on_promo,
        "chain_signals": has_chain_signals,
        "category": has_category_column,
    }
    disabled: dict[str, str] = {}
    for feat_name, spec in FEATURE_REGISTRY.items():
        missing = [col for col in spec.required_inputs if not available.get(col, False)]
        if missing:
            reason = f"missing required input(s): {', '.join(missing)}"
            disabled[feat_name] = reason
            if log_disabled:
                logger.info("Evidence feature disabled (%s): %s", feat_name, reason)
    return disabled


def build_store_feature_context(
    *,
    dates: Sequence[date],
    sku_ids: Sequence[str],
    units_sold: NDArray[np.float64],
    on_hand: NDArray[np.float64] | None,
    recorded: NDArray[np.bool_],
    on_promo: NDArray[np.bool_] | None = None,
    chain_signals: ChainSignals | None = None,
    sku_categories: Sequence[str | None] | Mapping[str, str | None] | None = None,
    config: EngineConfig | None = None,
    log_disabled: bool = True,
) -> StoreFeatureContext:
    """Build causal cumulative arrays for fast L4 evidence extraction on one store."""
    cfg = config if config is not None else EngineConfig()
    skus = tuple(str(s) for s in sku_ids)
    date_tuple = tuple(dates)
    n_skus = len(skus)
    n_days = len(date_tuple)

    has_on_hand = on_hand is not None
    has_on_promo = on_promo is not None
    has_chain_signals = (
        chain_signals is not None
        and chain_signals.sku_obs_cum_sales is not None
        and chain_signals.sku_obs_cum_count is not None
    )

    if sku_categories is None:
        cat_tuple: tuple[str | None, ...] = tuple(None for _ in skus)
    elif isinstance(sku_categories, Mapping):
        cat_tuple = tuple(
            (str(sku_categories[s]).strip() or None)
            if s in sku_categories and sku_categories[s] is not None
            else None
            for s in skus
        )
    else:
        if len(sku_categories) != n_skus:
            raise ValueError("sku_categories length must match sku_ids length.")
        cat_tuple = tuple(
            (str(c).strip() or None) if c is not None else None for c in sku_categories
        )

    has_category_column = any(c is not None for c in cat_tuple)
    disabled_by_column = _check_missing_inputs(
        has_on_hand=has_on_hand,
        has_on_promo=has_on_promo,
        has_chain_signals=has_chain_signals,
        has_category_column=has_category_column,
        log_disabled=log_disabled,
    )

    closed_days = detect_closed_store_days(
        units_sold=units_sold,
        recorded=recorded,
        min_skus=cfg.closed_day_min_skus,
    )
    obs_valid = recorded & (~closed_days[None, :]) & np.isfinite(units_sold) & (units_sold >= 0.0)
    obs_sales = np.where(obs_valid, units_sold, 0.0)
    store_obs_cum_sales = np.cumsum(obs_sales, axis=1)
    store_obs_cum_count = np.cumsum(obs_valid.astype(np.int64), axis=1)
    rec_cum = np.cumsum((recorded & (~closed_days[None, :])).astype(np.int64), axis=1)

    promo_cum: NDArray[np.int64] | None = None
    if on_promo is not None:
        promo_valid = recorded & (~closed_days[None, :]) & on_promo.astype(bool, copy=False)
        promo_cum = np.cumsum(promo_valid.astype(np.int64), axis=1)

    frozen_run_hist: NDArray[np.int64] | None = None
    replenish_gap_hist: NDArray[np.int64] | None = None
    if on_hand is not None:
        eff_on_hand = causal_forward_fill_on_hand(on_hand=on_hand, recorded=recorded)
        frozen_run_hist = np.zeros((n_skus, n_days), dtype=np.int64)
        replenish_gap_hist = np.full((n_skus, n_days), -1, dtype=np.int64)

        has_prev = np.zeros(n_skus, dtype=bool)
        prev_stock = np.zeros(n_skus, dtype=np.float64)
        frozen_run = np.zeros(n_skus, dtype=np.int64)
        last_replenish_day = np.full(n_skus, -1, dtype=np.int64)
        first_stock_day = np.full(n_skus, -1, dtype=np.int64)

        for t in range(n_days):
            oh_t = eff_on_hand[:, t]
            valid_t = recorded[:, t] & np.isfinite(oh_t)
            first_hit = valid_t & (first_stock_day < 0)
            first_stock_day[first_hit] = t

            increased = valid_t & has_prev & (oh_t > prev_stock)
            last_replenish_day[increased] = t

            unchanged_pos = valid_t & has_prev & (oh_t == prev_stock) & (oh_t > 0.0)
            changed_or_zero = valid_t & (~unchanged_pos)
            frozen_run[unchanged_pos] += 1
            frozen_run[changed_or_zero] = np.where(oh_t[changed_or_zero] > 0.0, 1, 0)

            has_prev = has_prev | valid_t
            prev_stock = np.where(valid_t, oh_t, prev_stock)

            ref_day = np.where(last_replenish_day >= 0, last_replenish_day, first_stock_day)
            replenish_gap_hist[:, t] = np.where(ref_day >= 0, t - ref_day, -1)
            frozen_run_hist[:, t] = frozen_run

    cat_cum_sales: dict[str, NDArray[np.float64]] = {}
    cat_cum_count: dict[str, NDArray[np.int64]] = {}
    cat_sku_counts: dict[str, int] = {}
    if has_category_column:
        by_cat: dict[str, list[int]] = {}
        for idx, cat in enumerate(cat_tuple):
            if cat is not None:
                by_cat.setdefault(cat, []).append(idx)
        for cat, member_idxs in by_cat.items():
            idx_arr = np.asarray(member_idxs, dtype=np.int64)
            cat_sku_counts[cat] = len(member_idxs)
            cat_cum_sales[cat] = store_obs_cum_sales[idx_arr, :].sum(axis=0)
            cat_cum_count[cat] = store_obs_cum_count[idx_arr, :].sum(axis=0)

    return StoreFeatureContext(
        sku_ids=skus,
        dates=date_tuple,
        n_skus=n_skus,
        n_days=n_days,
        has_on_hand=has_on_hand,
        has_on_promo=has_on_promo,
        has_chain_signals=has_chain_signals,
        has_category_column=has_category_column,
        disabled_by_column=disabled_by_column,
        store_obs_cum_sales=store_obs_cum_sales,
        store_obs_cum_count=store_obs_cum_count,
        rec_cum=rec_cum,
        promo_cum=promo_cum,
        frozen_run_hist=frozen_run_hist,
        replenish_gap_hist=replenish_gap_hist,
        chain_signals=chain_signals,
        sku_categories=cat_tuple,
        cat_cum_sales=cat_cum_sales,
        cat_cum_count=cat_cum_count,
        cat_sku_counts=cat_sku_counts,
        config=cfg,
    )


def _window_sum(cum_vec: NDArray[Any], start: int, end: int) -> float:
    """Inclusive prefix range `[start, end]` sum from 1D cumulative vector."""
    if end < start or end < 0:
        return 0.0
    hi = float(cum_vec[end])
    lo = float(cum_vec[start - 1]) if start > 0 else 0.0
    return max(0.0, hi - lo)


def extract_candidate_features(
    *,
    ctx: StoreFeatureContext,
    sku_idx: int,
    day_idx: int,
    silent_days: int,
    expected_daily: float,
    expected_lost_units: float,
    last_on_hand: float,
    posterior_phantom: float,
    abstain: bool = False,
) -> EvidenceFeatureResult:
    """Extract strictly causal (`< day_idx`) L4 evidence features for one `(sku_idx, day_idx)`."""
    cfg = ctx.config
    disabled = dict(ctx.disabled_by_column)
    hist_end = day_idx - 1
    win_len = max(1, cfg.feature_recent_window_days)
    base_len = max(1, cfg.feature_baseline_window_days)
    rec_start = max(0, day_idx - win_len)
    rec_span = max(0, hist_end - rec_start + 1)

    rec_days_win = (
        int(_window_sum(ctx.rec_cum[sku_idx], rec_start, hist_end)) if hist_end >= 0 else 0
    )
    missing_days_win = max(0, rec_span - rec_days_win)
    recorded_ratio = rec_days_win / rec_span if rec_span > 0 else 0.0

    values: dict[str, Any] = {
        "days_silent_recorded": int(silent_days),
        "expected_daily": round(float(expected_daily), 4) if np.isfinite(expected_daily) else None,
        "expected_lost_units": (
            round(float(expected_lost_units), 2) if np.isfinite(expected_lost_units) else 0.0
        ),
        "posterior_phantom": round(float(posterior_phantom), 4),
        "recorded_ratio": round(recorded_ratio, 4),
        "missing_days_window": missing_days_win,
        "abstain": bool(abstain),
    }

    if ctx.has_on_hand and np.isfinite(last_on_hand):
        values["last_on_hand"] = round(float(last_on_hand), 2)
        if np.isfinite(expected_daily) and expected_daily > 0.0 and not abstain:
            values["days_of_cover"] = round(float(last_on_hand) / float(expected_daily), 2)
        else:
            disabled["days_of_cover"] = "expected_daily unavailable or abstained"

        if hist_end >= 0 and ctx.frozen_run_hist is not None:
            frozen_days = int(ctx.frozen_run_hist[sku_idx, hist_end])
            values["frozen_days"] = frozen_days
            values["frozen_stock"] = bool(
                last_on_hand > 0.0 and frozen_days >= cfg.feature_frozen_min_days
            )
        if hist_end >= 0 and ctx.replenish_gap_hist is not None:
            gap = int(ctx.replenish_gap_hist[sku_idx, hist_end])
            if gap >= 0:
                values["replenishment_gap"] = gap
            else:
                disabled["replenishment_gap"] = "no prior stock record observed before target_date"
    elif "days_of_cover" not in disabled:
        disabled["days_of_cover"] = "last_on_hand unavailable"

    # Promotion overlap across the active silent stretch strictly < day_idx
    if ctx.has_on_promo and ctx.promo_cum is not None:
        if hist_end >= 0 and silent_days > 0:
            sil_start = max(0, day_idx - silent_days)
            promo_hits = int(_window_sum(ctx.promo_cum[sku_idx], sil_start, hist_end))
            values["promotion_overlap"] = round(min(1.0, promo_hits / max(1, silent_days)), 4)
        else:
            values["promotion_overlap"] = 0.0

    # Peer-store sales ratio & chain-wide trend (strictly < day_idx)
    if (
        ctx.has_chain_signals
        and ctx.chain_signals is not None
        and ctx.chain_signals.sku_obs_cum_sales is not None
        and ctx.chain_signals.sku_obs_cum_count is not None
        and hist_end >= 0
    ):
        base_end = rec_start - 1
        base_start = max(0, rec_start - base_len)
        peer_cum_sales = (
            ctx.chain_signals.sku_obs_cum_sales[sku_idx] - ctx.store_obs_cum_sales[sku_idx]
        )
        peer_cum_cnt = (
            ctx.chain_signals.sku_obs_cum_count[sku_idx] - ctx.store_obs_cum_count[sku_idx]
        )

        rec_peer_cnt = _window_sum(peer_cum_cnt, rec_start, hist_end)
        rec_peer_sales = _window_sum(peer_cum_sales, rec_start, hist_end)
        base_peer_cnt = _window_sum(peer_cum_cnt, base_start, base_end)
        base_peer_sales = _window_sum(peer_cum_sales, base_start, base_end)

        if base_peer_cnt > 0 and rec_peer_cnt > 0:
            base_peer_rate = base_peer_sales / base_peer_cnt
            if base_peer_rate >= cfg.feature_min_baseline_rate:
                rec_peer_rate = rec_peer_sales / rec_peer_cnt
                values["peer_store_sales_ratio"] = round(rec_peer_rate / base_peer_rate, 4)
            else:
                disabled["peer_store_sales_ratio"] = "peer baseline rate below minimum floor"
        else:
            disabled["peer_store_sales_ratio"] = "insufficient peer history before target_date"

        if (
            ctx.chain_signals.chain_obs_cum_sales is not None
            and ctx.chain_signals.chain_obs_cum_count is not None
        ):
            rec_chain_cnt = _window_sum(ctx.chain_signals.chain_obs_cum_count, rec_start, hist_end)
            rec_chain_sales = _window_sum(
                ctx.chain_signals.chain_obs_cum_sales, rec_start, hist_end
            )
            base_chain_cnt = _window_sum(
                ctx.chain_signals.chain_obs_cum_count, base_start, base_end
            )
            base_chain_sales = _window_sum(
                ctx.chain_signals.chain_obs_cum_sales, base_start, base_end
            )
            if base_chain_cnt > 0 and rec_chain_cnt > 0:
                base_chain_rate = base_chain_sales / base_chain_cnt
                if base_chain_rate >= cfg.feature_min_baseline_rate:
                    rec_chain_rate = rec_chain_sales / rec_chain_cnt
                    values["chain_wide_trend"] = round(rec_chain_rate / base_chain_rate, 4)
                else:
                    disabled["chain_wide_trend"] = "chain baseline rate below minimum floor"
            else:
                disabled["chain_wide_trend"] = "insufficient chain history before target_date"

    # Sibling / substitute uplift (only if category column exists & SKU has sibling SKUs)
    if ctx.has_category_column and hist_end >= 0:
        cat = ctx.sku_categories[sku_idx]
        if cat is None or cat not in ctx.cat_cum_sales:
            disabled["sibling_substitute_uplift"] = "sku has no category value"
        elif ctx.cat_sku_counts.get(cat, 0) - 1 < cfg.feature_min_sibling_skus:
            disabled["sibling_substitute_uplift"] = f"no sibling SKUs in category '{cat}'"
        else:
            sib_sales_cum = ctx.cat_cum_sales[cat] - ctx.store_obs_cum_sales[sku_idx]
            sib_cnt_cum = ctx.cat_cum_count[cat] - ctx.store_obs_cum_count[sku_idx]
            base_end = rec_start - 1
            base_start = max(0, rec_start - base_len)

            rec_sib_cnt = _window_sum(sib_cnt_cum, rec_start, hist_end)
            rec_sib_sales = _window_sum(sib_sales_cum, rec_start, hist_end)
            base_sib_cnt = _window_sum(sib_cnt_cum, base_start, base_end)
            base_sib_sales = _window_sum(sib_sales_cum, base_start, base_end)

            if base_sib_cnt > 0 and rec_sib_cnt > 0:
                base_sib_rate = base_sib_sales / base_sib_cnt
                if base_sib_rate >= cfg.feature_min_baseline_rate:
                    rec_sib_rate = rec_sib_sales / rec_sib_cnt
                    values["sibling_substitute_uplift"] = round(
                        (rec_sib_rate - base_sib_rate) / base_sib_rate, 4
                    )
                else:
                    disabled["sibling_substitute_uplift"] = (
                        "sibling category baseline rate below floor"
                    )
            else:
                disabled["sibling_substitute_uplift"] = (
                    "insufficient sibling history before target_date"
                )

    return EvidenceFeatureResult(values=values, disabled_features=disabled)
