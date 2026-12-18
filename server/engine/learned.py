"""Gated deterministic LightGBM re-ranker and shared causal (<= D-1) feature extractor.

Invariants:
    - No imports from `app`; no file I/O; no wall-clock access.
    - Every observation, stock, promo, and peer feature for date `D` uses strictly `< D`.
    - `store_id`, `sku_id`, and `label_split` are never included in feature vectors.
    - Training and submission invoke the exact same `build_day_candidate_features` function.
"""

from __future__ import annotations

import json
import math
from collections.abc import Mapping, Sequence
from collections.abc import Set as AbstractSet
from dataclasses import dataclass
from datetime import date
from typing import Any

import lightgbm as lgb
import numpy as np
from numpy.typing import NDArray
from scipy.optimize import minimize

from engine.config import EngineConfig
from engine.demand import (
    StoreDemandEstimate,
    causal_forward_fill_on_hand,
    detect_closed_store_days,
)
from engine.features import StoreFeatureContext, extract_candidate_features
from engine.filter import FilterDayState
from engine.optimise import (
    OptimiseCandidate,
    estimate_p_delisted,
    is_delisted_decoy_signature,
    rank_candidates,
)
from engine.typology import classify_candidate, to_official_predicted_type

TYPE_LABELS: tuple[str, ...] = ("phantom", "misplaced", "delisted")
SHELF_LIFE_CODES: dict[str, int] = {
    "long": 0,
    "short": 1,
    "chilled": 2,
    "frozen": 3,
}
STORE_FORMAT_CODES: dict[str, int] = {
    "hyper": 0,
    "market": 1,
    "express": 2,
}
REGION_CODES: dict[str, int] = {
    "north": 0,
    "south": 1,
    "east": 2,
    "west": 3,
    "central": 4,
}

FEATURE_NAMES: tuple[str, ...] = (
    "silent_run_length",
    "rate_7d_before_run",
    "rate_28d_before_run",
    "rate_ratio_7_to_28",
    "on_hand_eod_d1",
    "on_hand_change_7d",
    "on_hand_change_28d",
    "days_since_oh_increase",
    "days_since_big_oh_jump",
    "days_since_month_start",
    "weekday_of_d",
    "day_of_month_d",
    "case_pack",
    "unit_price_inr",
    "unit_margin_inr",
    "shelf_life_class_code",
    "category_code",
    "sub_category_code",
    "store_format_code",
    "size_sqft",
    "city_tier",
    "region_code",
    "promo_days_last_14",
    "promo_in_silent_run_ratio",
    "promo_target_day",
    "days_to_nearest_holiday",
    "days_since_last_holiday",
    "is_exact_holiday_fixed",
    "is_uncertain_holiday_window",
    "share_stores_silent_sku_d1",
    "share_store_skus_silent_d1",
    "peer_store_sales_ratio",
    "chain_wide_trend",
    "cum_zero_days_last_60",
    "rule_posterior",
    "rule_unclipped_log_odds",
    "rule_expected_lost_units",
    "rule_expected_daily",
    "rule_is_delisted_decoy",
    "rule_rank",
)


@dataclass(frozen=True)
class HolidayEntry:
    """One parsed row from `holiday_calendar.csv`."""

    holiday_date: date
    scope: str
    date_certainty: str


@dataclass(frozen=True)
class SkuMetaFeatures:
    """Static SKU catalog attributes (zero identifiers)."""

    case_pack: float = 1.0
    unit_price_inr: float = 0.0
    unit_margin_inr: float = 0.0
    shelf_life_class_code: int = -1
    category_code: int = -1
    sub_category_code: int = -1


@dataclass(frozen=True)
class StoreMetaFeatures:
    """Static store attributes (`label_split` and `store_id` intentionally excluded)."""

    store_format_code: int = -1
    size_sqft: float = 0.0
    city_tier: int = -1
    region_code: int = -1
    region_name: str = ""


@dataclass(frozen=True)
class StoreLearnedContext:
    """Precomputed causal `< D` arrays for shared training/inference feature extraction."""

    sku_ids: tuple[str, ...]
    dates: tuple[date, ...]
    eff_on_hand: NDArray[np.float64]
    big_jump_gap_hist: NDArray[np.int64]
    zero_cum: NDArray[np.int64]
    store_silent_share_by_day: NDArray[np.float64]
    store_sku_silent_mat: NDArray[np.bool_]
    store_sku_active_mat: NDArray[np.bool_]
    promo_cum: NDArray[np.int64]
    sku_meta_arr: tuple[SkuMetaFeatures, ...]
    store_meta: StoreMetaFeatures


@dataclass(frozen=True)
class DayCandidateBatch:
    """Top-K rule candidates for one `(store_id, target_date)` paired with `FEATURE_NAMES`."""

    store_id: str
    target_date: date
    sku_ids: tuple[str, ...]
    rule_ranks: tuple[int, ...]
    rule_scores: tuple[float, ...]
    rule_predicted_types: tuple[str, ...]
    rule_candidate_types: tuple[str, ...]
    rule_is_hypotheses: tuple[bool, ...]
    rule_is_decoys: tuple[bool, ...]
    silent_days: tuple[int, ...]
    expected_dailies: tuple[float, ...]
    expected_lost_units: tuple[float, ...]
    last_on_hands: tuple[float, ...]
    evidence_dicts: tuple[dict[str, Any], ...]
    features: NDArray[np.float64]  # (len(sku_ids), len(FEATURE_NAMES))


@dataclass(frozen=True)
class PlattCalibrator:
    """1D logistic (Platt) probability calibrator fitted strictly out-of-fold."""

    slope: float
    intercept: float

    def predict(self, margins: NDArray[np.float64]) -> NDArray[np.float64]:
        """Return calibrated probability in `(0, 1)`."""
        z = np.clip(self.slope * margins + self.intercept, -40.0, 40.0)
        return np.asarray(1.0 / (1.0 + np.exp(-z)), dtype=np.float64)


@dataclass(frozen=True)
class CalibrationBin:
    """One decile calibration row for reporting."""

    bin_index: int
    count: int
    mean_calibrated_prob: float
    empirical_hit_rate: float


@dataclass
class LearnedModelBundle:
    """Portable, JSON-serialisable LightGBM ranker + 3-class type classifier + Platt calibrator."""

    ranker_model_str: str
    type_model_str: str
    calibrator: PlattCalibrator
    feature_names: tuple[str, ...]
    category_vocab: dict[str, int]
    sub_category_vocab: dict[str, int]
    metadata: dict[str, Any]
    _rank_booster: lgb.Booster | None = None
    _type_booster: lgb.Booster | None = None

    def get_rank_booster(self) -> lgb.Booster:
        """Lazily load and cache the LightGBM ranker booster from its model string."""
        if self._rank_booster is None:
            self._rank_booster = lgb.Booster(model_str=self.ranker_model_str)
        return self._rank_booster

    def get_type_booster(self) -> lgb.Booster:
        """Lazily load and cache the LightGBM 3-class type booster from its model string."""
        if self._type_booster is None:
            self._type_booster = lgb.Booster(model_str=self.type_model_str)
        return self._type_booster

    def predict_calibrated_scores(
        self,
        features: NDArray[np.float64],
    ) -> tuple[NDArray[np.float64], NDArray[np.float64], NDArray[np.float64]]:
        """Predict `(calibrated_hit_prob, raw_rank_margin, type_probs_3col)`."""
        if features.shape[0] == 0:
            return (
                np.empty(0, dtype=np.float64),
                np.empty(0, dtype=np.float64),
                np.empty((0, 3), dtype=np.float64),
            )
        rank_booster = self.get_rank_booster()
        raw_margin = np.asarray(
            rank_booster.predict(features, raw_score=True),
            dtype=np.float64,
        )
        cal_prob = self.calibrator.predict(raw_margin)
        type_booster = self.get_type_booster()
        type_probs = np.asarray(type_booster.predict(features), dtype=np.float64)
        if type_probs.ndim == 1:
            type_probs = type_probs.reshape(-1, 3)
        return cal_prob, raw_margin, type_probs

    def to_json_str(self) -> str:
        """Serialise model bundle cleanly to UTF-8 JSON (zero pickle)."""
        payload = {
            "ranker_model_str": self.ranker_model_str,
            "type_model_str": self.type_model_str,
            "calibrator": {
                "slope": self.calibrator.slope,
                "intercept": self.calibrator.intercept,
            },
            "feature_names": list(self.feature_names),
            "category_vocab": self.category_vocab,
            "sub_category_vocab": self.sub_category_vocab,
            "metadata": self.metadata,
        }
        return json.dumps(payload, indent=2)

    @classmethod
    def from_json_str(cls, raw_text: str) -> LearnedModelBundle:
        """Restore `LearnedModelBundle` from UTF-8 JSON."""
        data = json.loads(raw_text)
        cal = data["calibrator"]
        return cls(
            ranker_model_str=str(data["ranker_model_str"]),
            type_model_str=str(data["type_model_str"]),
            calibrator=PlattCalibrator(
                slope=float(cal["slope"]),
                intercept=float(cal["intercept"]),
            ),
            feature_names=tuple(str(x) for x in data["feature_names"]),
            category_vocab={str(k): int(v) for k, v in data["category_vocab"].items()},
            sub_category_vocab={str(k): int(v) for k, v in data["sub_category_vocab"].items()},
            metadata=dict(data.get("metadata", {})),
        )


def build_category_vocabs(
    sku_rows: Sequence[Mapping[str, Any]],
) -> tuple[dict[str, int], dict[str, int]]:
    """Build deterministic sorted vocabularies for `category` and `sub_category`."""
    cats = sorted(
        {
            str(r.get("category") or "").strip()
            for r in sku_rows
            if str(r.get("category") or "").strip()
        }
    )
    subs = sorted(
        {
            str(r.get("sub_category") or "").strip()
            for r in sku_rows
            if str(r.get("sub_category") or "").strip()
        }
    )
    return {c: i for i, c in enumerate(cats)}, {s: i for i, s in enumerate(subs)}


def parse_sku_meta_map(
    sku_rows: Sequence[Mapping[str, Any]],
    *,
    category_vocab: Mapping[str, int],
    sub_category_vocab: Mapping[str, int],
) -> dict[str, SkuMetaFeatures]:
    """Build `sku_id -> SkuMetaFeatures` mapping from master catalog rows."""
    out: dict[str, SkuMetaFeatures] = {}
    for row in sku_rows:
        kid = str(row.get("sku_id", "")).strip()
        if not kid:
            continue
        cat = str(row.get("category") or "").strip()
        sub = str(row.get("sub_category") or "").strip()
        slc = str(row.get("shelf_life_class") or "").strip().lower()
        raw_cp = row.get("case_pack")
        raw_price = row.get("unit_price_inr") or row.get("unit_price")
        raw_margin = row.get("unit_margin_inr") or row.get("unit_margin")
        out[kid] = SkuMetaFeatures(
            case_pack=float(raw_cp) if raw_cp not in (None, "") else 1.0,
            unit_price_inr=float(raw_price) if raw_price not in (None, "") else 0.0,
            unit_margin_inr=float(raw_margin) if raw_margin not in (None, "") else 0.0,
            shelf_life_class_code=SHELF_LIFE_CODES.get(slc, -1),
            category_code=category_vocab.get(cat, -1),
            sub_category_code=sub_category_vocab.get(sub, -1),
        )
    return out


def parse_store_meta_map(store_rows: Sequence[Mapping[str, Any]]) -> dict[str, StoreMetaFeatures]:
    """Build `store_id -> StoreMetaFeatures` mapping (excluding `label_split` and `store_id`)."""
    out: dict[str, StoreMetaFeatures] = {}
    for row in store_rows:
        sid = str(row.get("store_id", "")).strip()
        if not sid:
            continue
        fmt = str(row.get("format") or row.get("store_format") or "").strip().lower()
        reg = str(row.get("region") or "").strip().lower()
        raw_sqft = row.get("size_sqft")
        raw_tier = row.get("city_tier")
        out[sid] = StoreMetaFeatures(
            store_format_code=STORE_FORMAT_CODES.get(fmt, -1),
            size_sqft=float(raw_sqft) if raw_sqft not in (None, "") else 0.0,
            city_tier=int(raw_tier) if raw_tier not in (None, "") else -1,
            region_code=REGION_CODES.get(reg, -1),
            region_name=reg,
        )
    return out


def _holiday_matches_region(scope: str, region_name: str) -> bool:
    s = scope.strip().lower()
    if s in ("", "national", "all"):
        return True
    if not region_name:
        return True
    return region_name in s.split("_")


def _holiday_features_for_date(
    *,
    target_date: date,
    region_name: str,
    holidays: Sequence[HolidayEntry],
    cap_days: int,
) -> tuple[float, float, float, float]:
    """Return `(days_to_nearest, days_since_last, is_exact_fixed, is_uncertain_window)`."""
    if not holidays:
        cap_f = float(cap_days)
        return cap_f, cap_f, 0.0, 0.0

    nearest = cap_days
    since_last = cap_days
    exact_fixed = 0.0
    uncertain_win = 0.0
    for h in holidays:
        if not _holiday_matches_region(h.scope, region_name):
            continue
        diff = (h.holiday_date - target_date).days
        abs_d = abs(diff)
        if abs_d < nearest:
            nearest = abs_d
        if diff <= 0 and abs_d < since_last:
            since_last = abs_d
        is_fixed = h.date_certainty.strip().lower() == "fixed"
        if diff == 0 and is_fixed:
            exact_fixed = 1.0
        if not is_fixed and abs_d <= 1:
            uncertain_win = 1.0
    return float(nearest), float(since_last), exact_fixed, uncertain_win


def _window_sum_int(cum_vec: NDArray[np.int64], start: int, end: int) -> int:
    if end < start or end < 0:
        return 0
    hi = int(cum_vec[end])
    lo = int(cum_vec[start - 1]) if start > 0 else 0
    return max(0, hi - lo)


def _window_sum_float(cum_vec: NDArray[np.float64], start: int, end: int) -> float:
    if end < start or end < 0:
        return 0.0
    hi = float(cum_vec[end])
    lo = float(cum_vec[start - 1]) if start > 0 else 0.0
    return max(0.0, hi - lo)


def precompute_store_learned_context(
    *,
    dates: Sequence[date],
    sku_ids: Sequence[str],
    units_sold: NDArray[np.float64],
    on_hand: NDArray[np.float64],
    recorded: NDArray[np.bool_],
    on_promo: NDArray[np.bool_] | None,
    sku_meta_map: Mapping[str, SkuMetaFeatures] | None = None,
    store_meta: StoreMetaFeatures | None = None,
    config: EngineConfig | None = None,
) -> StoreLearnedContext:
    """Precompute causal `< D` arrays for shared training and submission feature building."""
    cfg = config if config is not None else EngineConfig()
    skus = tuple(str(s) for s in sku_ids)
    date_tuple = tuple(dates)
    n_skus = len(skus)
    n_days = len(date_tuple)

    s_meta = store_meta if store_meta is not None else StoreMetaFeatures()
    sku_meta_arr = tuple(
        (
            sku_meta_map.get(kid, SkuMetaFeatures())
            if sku_meta_map is not None
            else SkuMetaFeatures()
        )
        for kid in skus
    )
    case_packs = np.array([m.case_pack for m in sku_meta_arr], dtype=np.float64)

    closed_days = detect_closed_store_days(
        units_sold=units_sold,
        recorded=recorded,
        min_skus=cfg.closed_day_min_skus,
    )
    eff_oh = causal_forward_fill_on_hand(on_hand=on_hand, recorded=recorded)

    obs_valid = recorded & (~closed_days[None, :]) & np.isfinite(units_sold) & (units_sold >= 0.0)
    zero_valid = obs_valid & (units_sold == 0.0)
    zero_cum = np.cumsum(zero_valid.astype(np.int64), axis=1)

    rec_day_cnt = np.maximum(1, obs_valid.sum(axis=0))
    silent_day_cnt = zero_valid.sum(axis=0)
    store_silent_share_by_day = np.where(
        obs_valid.sum(axis=0) > 0,
        silent_day_cnt / rec_day_cnt,
        0.0,
    )

    promo_mat = (
        on_promo.astype(bool, copy=False)
        if on_promo is not None
        else np.zeros((n_skus, n_days), dtype=bool)
    )
    promo_valid = recorded & (~closed_days[None, :]) & promo_mat
    promo_cum = np.cumsum(promo_valid.astype(np.int64), axis=1)

    # Track days since last large non-sales stock jump (count or adjustment) strictly < D
    big_jump_gap_hist = np.full((n_skus, n_days), -1, dtype=np.int64)
    if n_skus > 0 and n_days > 0:
        has_prev = np.zeros(n_skus, dtype=bool)
        prev_oh = np.zeros(n_skus, dtype=np.float64)
        last_jump_day = np.full(n_skus, -1, dtype=np.int64)
        first_stock_day = np.full(n_skus, -1, dtype=np.int64)
        jump_thresh_base = np.maximum(cfg.learned_big_jump_min_units, case_packs)

        for t in range(n_days):
            oh_t = eff_oh[:, t]
            v_t = recorded[:, t] & np.isfinite(oh_t)
            first_hit = v_t & (first_stock_day < 0)
            first_stock_day[first_hit] = t

            sold_t = np.where(obs_valid[:, t], units_sold[:, t], 0.0)
            raw_delta = np.where(v_t & has_prev, np.abs(oh_t - prev_oh), 0.0)
            # Net unexplained adjustment = |(oh_t - prev_oh) + sold_t|
            adj_delta = np.where(v_t & has_prev, np.abs((oh_t - prev_oh) + sold_t), 0.0)
            thresh_t = np.maximum(
                jump_thresh_base, cfg.learned_big_jump_ratio * np.maximum(1.0, prev_oh)
            )
            big_jump = (
                v_t
                & has_prev
                & (raw_delta >= thresh_t)
                & (adj_delta >= cfg.learned_big_jump_min_units)
            )
            last_jump_day[big_jump] = t

            has_prev = has_prev | v_t
            prev_oh = np.where(v_t, oh_t, prev_oh)
            ref_d = np.where(last_jump_day >= 0, last_jump_day, first_stock_day)
            big_jump_gap_hist[:, t] = np.where(ref_d >= 0, t - ref_d, -1)

    return StoreLearnedContext(
        sku_ids=skus,
        dates=date_tuple,
        eff_on_hand=eff_oh,
        big_jump_gap_hist=big_jump_gap_hist,
        zero_cum=zero_cum,
        store_silent_share_by_day=store_silent_share_by_day,
        store_sku_silent_mat=zero_valid,
        store_sku_active_mat=obs_valid,
        promo_cum=promo_cum,
        sku_meta_arr=sku_meta_arr,
        store_meta=s_meta,
    )


def build_day_candidate_features(
    *,
    store_id: str,
    target_date: date,
    day_idx: int,
    state_before_day: FilterDayState,
    demand_estimate: StoreDemandEstimate,
    feature_context: StoreFeatureContext,
    learned_context: StoreLearnedContext,
    holidays: Sequence[HolidayEntry] = (),
    on_promo_target_day: NDArray[np.bool_] | None = None,
    pool_size: int | None = None,
    systemic_skus: AbstractSet[str] | None = None,
    config: EngineConfig | None = None,
) -> DayCandidateBatch:
    """Select top-K rule candidates (on_hand > 0 at D-1) and compute exact causal D-1 features.

    This single shared function is invoked identically during training (`cli/train.py`),
    submission (`cli/submit.py`), and leakage/as-of verification tests.
    """
    cfg = config if config is not None else EngineConfig()
    k_limit = cfg.learned_candidate_pool_size if pool_size is None else max(1, int(pool_size))

    posteriors = state_before_day.posteriors(cfg)
    unclipped_lo = state_before_day.get_unclipped_log_odds()
    silent = state_before_day.silent_days
    last_oh = state_before_day.last_on_hand
    expected_demand = demand_estimate.expected_demand[:, day_idx]
    abstain = demand_estimate.abstain[:, day_idx]

    stock_ok = (
        np.isfinite(last_oh) & (last_oh > 0.0) & np.isfinite(posteriors) & np.isfinite(unclipped_lo)
    )
    eligible_idxs = np.flatnonzero(stock_ok)
    if len(eligible_idxs) == 0:
        return DayCandidateBatch(
            store_id=store_id,
            target_date=target_date,
            sku_ids=(),
            rule_ranks=(),
            rule_scores=(),
            rule_predicted_types=(),
            rule_candidate_types=(),
            rule_is_hypotheses=(),
            rule_is_decoys=(),
            silent_days=(),
            expected_dailies=(),
            expected_lost_units=(),
            last_on_hands=(),
            evidence_dicts=(),
            features=np.empty((0, len(FEATURE_NAMES)), dtype=np.float64),
        )

    primary_mask = (
        (~abstain)
        & np.isfinite(expected_demand)
        & (expected_demand >= cfg.min_expected_daily_rate)
        & (silent >= cfg.min_silent_days)
        & (posteriors >= cfg.filter_min_score_threshold)
        & stock_ok
    )

    has_pre = (silent > 0) & (state_before_day.get_pre_run_count() >= cfg.min_history_days)
    cum_dem = state_before_day.get_cum_demand_lost()
    fallback_lost = np.where(np.isfinite(expected_demand), expected_demand, 0.0) * silent.astype(
        np.float64
    )
    dem_lost = np.where(cum_dem > 0.0, cum_dem, fallback_lost)
    lost_arr = np.where(
        has_pre,
        state_before_day.get_pre_run_rate() * silent.astype(np.float64),
        dem_lost,
    )

    frozen_vec = state_before_day.get_frozen_days()
    rep_gap_vec = state_before_day.get_replenish_gap()

    # Fast causal pre-screening on non-primary items when pool_size > primaries so we still
    # classify all primary candidates + top non-primary candidates cleanly via Prompt 8 rules.
    primary_idxs = np.flatnonzero(primary_mask)
    fallback_idxs = np.flatnonzero(stock_ok & (~primary_mask))
    keep_fallback_n = max(k_limit + 40, (k_limit - len(primary_idxs)) + 40)
    if len(fallback_idxs) > keep_fallback_n:
        f_order = sorted(
            fallback_idxs.tolist(),
            key=lambda k: (
                1 if bool(abstain[k]) else 0,
                -(float(posteriors[k]) * (1.0 + max(0.0, float(lost_arr[k])))),
                -float(unclipped_lo[k]),
                state_before_day.sku_ids[k],
            ),
        )[:keep_fallback_n]
        eval_idxs = primary_idxs.tolist() + f_order
    else:
        eval_idxs = primary_idxs.tolist() + fallback_idxs.tolist()

    opt_inputs: list[OptimiseCandidate] = []
    meta_by_sku: dict[str, tuple[int, dict[str, Any], str, bool, bool, float, float, float]] = {}

    for k in eval_idxs:
        sku_id = state_before_day.sku_ids[k]
        sil = int(silent[k])
        raw_exp = expected_demand[k]
        exp_daily = (
            float(raw_exp)
            if np.isfinite(raw_exp)
            else float(state_before_day.last_expected_demand[k])
        )
        oh_val = float(last_oh[k])
        lost_val = float(lost_arr[k]) if np.isfinite(lost_arr[k]) else 0.0
        p_ws = min(1.0, max(0.0, float(posteriors[k])))
        lo_val = float(unclipped_lo[k])

        feat_res = extract_candidate_features(
            ctx=feature_context,
            sku_idx=k,
            day_idx=day_idx,
            silent_days=sil,
            expected_daily=exp_daily,
            expected_lost_units=lost_val,
            last_on_hand=oh_val,
            posterior_phantom=round(p_ws, 4),
            abstain=bool(abstain[k]),
        )
        ev_dict: dict[str, Any] = dict(feat_res.values)
        ev_dict["silent_days"] = sil
        decision = classify_candidate(ev_dict, config=cfg)
        pred_type = to_official_predicted_type(decision.candidate_type)
        ev_dict["trigger_evidence"] = dict(decision.trigger_evidence)
        ev_dict["rule_id"] = decision.rule_id
        ev_dict["is_hypothesis"] = decision.is_hypothesis
        ev_dict["predicted_type"] = pred_type
        if feat_res.disabled_features:
            ev_dict["disabled_features"] = dict(feat_res.disabled_features)

        f_days = ev_dict.get("frozen_days")
        if not isinstance(f_days, int):
            f_days = int(frozen_vec[k])
        r_gap = ev_dict.get("replenishment_gap")
        if not isinstance(r_gap, int):
            r_gap = int(rep_gap_vec[k])
        peer_r = ev_dict.get("peer_store_sales_ratio")
        peer_f = float(peer_r) if isinstance(peer_r, (int, float)) else None

        is_decoy_sig = is_delisted_decoy_signature(
            silent_days=sil,
            frozen_days=f_days,
            replenishment_gap=r_gap,
            last_on_hand=oh_val,
            peer_store_sales_ratio=peer_f,
            config=cfg,
        )
        p_del = estimate_p_delisted(
            silent_days=sil,
            predicted_type=pred_type,
            is_delisted_decoy=is_decoy_sig,
            peer_store_sales_ratio=peer_f,
            config=cfg,
        )
        opt_inputs.append(
            OptimiseCandidate(
                sku_id=sku_id,
                p_wrong_shelf=p_ws,
                unclipped_log_odds=lo_val,
                p_delisted=p_del,
                expected_lost_units=lost_val,
                silent_days=sil,
                is_delisted_decoy=is_decoy_sig,
                predicted_type=pred_type,
                has_stock=True,
                is_primary=bool(primary_mask[k]),
                unit_margin=learned_context.sku_meta_arr[k].unit_margin_inr,
                category=feature_context.sku_categories[k],
            )
        )
        meta_by_sku[sku_id] = (
            k,
            ev_dict,
            decision.candidate_type,
            decision.is_hypothesis,
            is_decoy_sig,
            exp_daily,
            lost_val,
            oh_val,
        )

    opt_res = rank_candidates(
        opt_inputs,
        objective=cfg.optimise_objective,
        max_items=k_limit,
        systemic_skus=systemic_skus,
        config=cfg,
    )

    n_cand = len(opt_res.choices)
    feats = np.zeros((n_cand, len(FEATURE_NAMES)), dtype=np.float64)
    hist_end = day_idx - 1

    # Calendar & holiday features derived solely from target_date + static store region
    days_since_month_start = float(target_date.day - 1)
    weekday_d = float(target_date.weekday())
    dom_d = float(target_date.day)
    s_meta = learned_context.store_meta
    h_near, h_since, h_fixed, h_uncert = _holiday_features_for_date(
        target_date=target_date,
        region_name=s_meta.region_name,
        holidays=holidays,
        cap_days=cfg.learned_holiday_cap_days,
    )
    store_silent_d1 = (
        float(learned_context.store_silent_share_by_day[hist_end]) if hist_end >= 0 else 0.0
    )

    chain_sig = feature_context.chain_signals
    has_cross_silent = (
        chain_sig is not None
        and chain_sig.sku_silent_daily_count is not None
        and chain_sig.sku_active_daily_count is not None
        and hist_end >= 0
    )

    out_skus: list[str] = []
    out_ranks: list[int] = []
    out_scores: list[float] = []
    out_ptypes: list[str] = []
    out_ctypes: list[str] = []
    out_hyps: list[bool] = []
    out_decoys: list[bool] = []
    out_sil: list[int] = []
    out_expd: list[float] = []
    out_lost: list[float] = []
    out_oh: list[float] = []
    out_evs: list[dict[str, Any]] = []

    p14_start = max(0, day_idx - cfg.learned_promo_window_days)
    z60_start = max(0, day_idx - cfg.learned_zero_window_days)
    oh_7_idx = day_idx - 7
    oh_28_idx = day_idx - 28

    for row_i, choice in enumerate(opt_res.choices):
        k, ev_dict, c_type, is_hyp, _is_dec_sig, exp_daily, lost_val, oh_val = meta_by_sku[
            choice.sku_id
        ]
        sil = int(silent[k])
        out_skus.append(choice.sku_id)
        out_ranks.append(choice.rank)
        out_scores.append(min(1.0, max(0.0, round(float(choice.score), 4))))
        out_ptypes.append(to_official_predicted_type(c_type))
        out_ctypes.append(c_type)
        out_hyps.append(is_hyp)
        out_decoys.append(choice.is_decoy_demoted)
        out_sil.append(sil)
        out_expd.append(exp_daily)
        out_lost.append(lost_val)
        out_oh.append(oh_val)
        out_evs.append(ev_dict)

        # Rate 7d and 28d strictly before silent run started
        run_start = max(0, day_idx - sil)
        pre_end = run_start - 1
        r7_s = max(0, run_start - 7)
        r28_s = max(0, run_start - 28)
        s7 = _window_sum_float(feature_context.store_obs_cum_sales[k], r7_s, pre_end)
        c7 = _window_sum_int(feature_context.store_obs_cum_count[k], r7_s, pre_end)
        s28 = _window_sum_float(feature_context.store_obs_cum_sales[k], r28_s, pre_end)
        c28 = _window_sum_int(feature_context.store_obs_cum_count[k], r28_s, pre_end)
        rate_7 = s7 / max(1, c7) if c7 > 0 else 0.0
        rate_28 = s28 / max(1, c28) if c28 > 0 else 0.0
        rate_ratio = (rate_7 + cfg.filter_eps) / (rate_28 + cfg.filter_eps)

        oh_7_val = (
            float(learned_context.eff_on_hand[k, oh_7_idx])
            if oh_7_idx >= 0 and np.isfinite(learned_context.eff_on_hand[k, oh_7_idx])
            else oh_val
        )
        oh_28_val = (
            float(learned_context.eff_on_hand[k, oh_28_idx])
            if oh_28_idx >= 0 and np.isfinite(learned_context.eff_on_hand[k, oh_28_idx])
            else oh_val
        )
        oh_chg_7 = oh_val - oh_7_val
        oh_chg_28 = oh_val - oh_28_val

        days_inc = float(max(0, int(rep_gap_vec[k]))) if int(rep_gap_vec[k]) >= 0 else 60.0
        raw_jump_gap = int(learned_context.big_jump_gap_hist[k, hist_end]) if hist_end >= 0 else -1
        days_jump = float(raw_jump_gap) if raw_jump_gap >= 0 else 60.0

        p14_cnt = float(_window_sum_int(learned_context.promo_cum[k], p14_start, hist_end))
        promo_sil_ratio = float(ev_dict.get("promotion_overlap") or 0.0)
        promo_d = (
            1.0
            if (
                cfg.use_target_day_promo
                and on_promo_target_day is not None
                and bool(on_promo_target_day[k])
            )
            else 0.0
        )

        if (
            has_cross_silent
            and chain_sig is not None
            and chain_sig.sku_silent_daily_count is not None
            and chain_sig.sku_active_daily_count is not None
        ):
            tot_sil = int(chain_sig.sku_silent_daily_count[k, hist_end]) - int(
                learned_context.store_sku_silent_mat[k, hist_end]
            )
            tot_act = int(chain_sig.sku_active_daily_count[k, hist_end]) - int(
                learned_context.store_sku_active_mat[k, hist_end]
            )
            share_other_sil = tot_sil / max(1, tot_act) if tot_act > 0 else store_silent_d1
        else:
            share_other_sil = store_silent_d1

        peer_ratio_f = float(ev_dict.get("peer_store_sales_ratio") or 1.0)
        chain_trend_f = float(ev_dict.get("chain_wide_trend") or 1.0)
        cum_zero_60 = float(_window_sum_int(learned_context.zero_cum[k], z60_start, hist_end))

        k_meta = learned_context.sku_meta_arr[k]
        feats[row_i] = np.array(
            [
                float(sil),
                rate_7,
                rate_28,
                rate_ratio,
                oh_val,
                oh_chg_7,
                oh_chg_28,
                days_inc,
                days_jump,
                days_since_month_start,
                weekday_d,
                dom_d,
                k_meta.case_pack,
                k_meta.unit_price_inr,
                k_meta.unit_margin_inr,
                float(k_meta.shelf_life_class_code),
                float(k_meta.category_code),
                float(k_meta.sub_category_code),
                float(s_meta.store_format_code),
                s_meta.size_sqft,
                float(s_meta.city_tier),
                float(s_meta.region_code),
                p14_cnt,
                promo_sil_ratio,
                promo_d,
                h_near,
                h_since,
                h_fixed,
                h_uncert,
                share_other_sil,
                store_silent_d1,
                peer_ratio_f,
                chain_trend_f,
                cum_zero_60,
                float(posteriors[k]),
                float(unclipped_lo[k]),
                lost_val,
                exp_daily if math.isfinite(exp_daily) else 0.0,
                1.0 if choice.is_decoy_demoted else 0.0,
                float(choice.rank),
            ],
            dtype=np.float64,
        )

    return DayCandidateBatch(
        store_id=store_id,
        target_date=target_date,
        sku_ids=tuple(out_skus),
        rule_ranks=tuple(out_ranks),
        rule_scores=tuple(out_scores),
        rule_predicted_types=tuple(out_ptypes),
        rule_candidate_types=tuple(out_ctypes),
        rule_is_hypotheses=tuple(out_hyps),
        rule_is_decoys=tuple(out_decoys),
        silent_days=tuple(out_sil),
        expected_dailies=tuple(out_expd),
        expected_lost_units=tuple(out_lost),
        last_on_hands=tuple(out_oh),
        evidence_dicts=tuple(out_evs),
        features=feats,
    )


def fit_platt_calibrator(
    raw_margins: NDArray[np.float64],
    y_binary: NDArray[np.int64],
) -> PlattCalibrator:
    """Fit 1D logistic calibration `sigmoid(a * margin + b)` on out-of-fold margins."""
    if len(raw_margins) == 0 or len(np.unique(y_binary)) < 2:
        return PlattCalibrator(slope=1.0, intercept=0.0)

    y = y_binary.astype(np.float64)
    m = np.asarray(raw_margins, dtype=np.float64)

    def _neg_ll(params: NDArray[np.float64]) -> float:
        a, b = float(params[0]), float(params[1])
        z = np.clip(a * m + b, -30.0, 30.0)
        # Stable log(1 + exp(z)) - y * z + small L2 regularizer
        loss = np.mean(np.logaddexp(0.0, z) - y * z)
        reg = 1e-4 * ((a - 1.0) ** 2 + b**2)
        return float(loss + reg)

    res = minimize(_neg_ll, x0=np.array([1.0, 0.0]), method="BFGS")
    return PlattCalibrator(slope=float(res.x[0]), intercept=float(res.x[1]))


def build_calibration_table(
    probs: NDArray[np.float64],
    y_binary: NDArray[np.int64],
    *,
    n_bins: int = 10,
) -> list[CalibrationBin]:
    """Compute quantile/equal-count calibration deciles on out-of-fold calibrated probabilities."""
    if len(probs) == 0:
        return []
    order = np.argsort(probs, kind="mergesort")
    sorted_p = probs[order]
    sorted_y = y_binary[order]
    splits = np.array_split(np.arange(len(probs)), min(n_bins, len(probs)))
    bins: list[CalibrationBin] = []
    for idx, chunk in enumerate(splits, start=1):
        if len(chunk) == 0:
            continue
        bins.append(
            CalibrationBin(
                bin_index=idx,
                count=len(chunk),
                mean_calibrated_prob=round(float(sorted_p[chunk].mean()), 4),
                empirical_hit_rate=round(float(sorted_y[chunk].mean()), 4),
            )
        )
    return bins


def train_lightgbm_models(
    *,
    x_train: NDArray[np.float64],
    y_rank_train: NDArray[np.int64],
    y_type_train: NDArray[np.int64],
    x_val: NDArray[np.float64],
    y_rank_val: NDArray[np.int64],
    y_type_val: NDArray[np.int64],
    config: EngineConfig | None = None,
) -> tuple[str, str, int, int]:
    """Train deterministic binary LightGBM ranker and 3-class type classifier with early stopping.

    Class-weighting is explicitly disabled (`class_weight=None`, `is_unbalance=False`).
    Returns `(ranker_model_str, type_model_str, best_rank_iter, best_type_iter)`.
    """
    cfg = config if config is not None else EngineConfig()
    base_params: dict[str, Any] = {
        "boosting_type": "gbdt",
        "learning_rate": cfg.learned_learning_rate,
        "num_leaves": cfg.learned_num_leaves,
        "max_depth": cfg.learned_max_depth,
        "min_child_samples": cfg.learned_min_child_samples,
        "subsample": 0.8,
        "subsample_freq": 1,
        "colsample_bytree": 0.8,
        "reg_lambda": 1.0,
        "is_unbalance": False,
        "seed": cfg.learned_seed,
        "deterministic": True,
        "force_col_wise": True,
        "num_threads": 1,
        "verbose": -1,
    }

    has_val = len(x_val) > 0 and len(np.unique(y_rank_val)) >= 2
    d_rank_tr = lgb.Dataset(x_train, label=y_rank_train, free_raw_data=False)
    rank_params = {**base_params, "objective": "binary", "metric": "binary_logloss"}
    if has_val:
        d_rank_va = lgb.Dataset(x_val, label=y_rank_val, reference=d_rank_tr, free_raw_data=False)
        rank_booster = lgb.train(
            rank_params,
            d_rank_tr,
            num_boost_round=cfg.learned_n_estimators,
            valid_sets=[d_rank_va],
            callbacks=[lgb.early_stopping(cfg.learned_early_stopping_rounds, verbose=False)],
        )
        best_rank_iter = int(rank_booster.best_iteration or cfg.learned_n_estimators)
    else:
        rank_booster = lgb.train(
            rank_params,
            d_rank_tr,
            num_boost_round=cfg.learned_n_estimators,
        )
        best_rank_iter = cfg.learned_n_estimators

    # Train 3-class classifier strictly on labelled rows (y_type >= 0 in {0, 1, 2})
    tr_mask = y_type_train >= 0
    val_mask = y_type_val >= 0
    x_t_tr = x_train[tr_mask]
    y_t_tr = y_type_train[tr_mask]
    x_t_va = x_val[val_mask]
    y_t_va = y_type_val[val_mask]

    # Ensure deterministic fallback if a tiny synthetic fixture lacks all 3 classes
    if len(np.unique(y_t_tr)) < 3:
        pad_x = (
            np.repeat(x_t_tr[:1], 3, axis=0) if len(x_t_tr) > 0 else np.zeros((3, x_train.shape[1]))
        )
        pad_y = np.array([0, 1, 2], dtype=np.int64)
        x_t_tr = np.vstack([x_t_tr, pad_x]) if len(x_t_tr) > 0 else pad_x
        y_t_tr = np.concatenate([y_t_tr, pad_y]) if len(y_t_tr) > 0 else pad_y

    d_type_tr = lgb.Dataset(x_t_tr, label=y_t_tr, free_raw_data=False)
    type_params = {
        **base_params,
        "objective": "multiclass",
        "num_class": 3,
        "metric": "multi_logloss",
    }
    if len(x_t_va) > 0 and len(np.unique(y_t_va)) >= 2:
        d_type_va = lgb.Dataset(x_t_va, label=y_t_va, reference=d_type_tr, free_raw_data=False)
        type_booster = lgb.train(
            type_params,
            d_type_tr,
            num_boost_round=cfg.learned_n_estimators,
            valid_sets=[d_type_va],
            callbacks=[lgb.early_stopping(cfg.learned_early_stopping_rounds, verbose=False)],
        )
        best_type_iter = int(type_booster.best_iteration or cfg.learned_n_estimators)
    else:
        type_booster = lgb.train(
            type_params,
            d_type_tr,
            num_boost_round=cfg.learned_n_estimators,
        )
        best_type_iter = cfg.learned_n_estimators

    return (
        str(rank_booster.model_to_string(num_iteration=best_rank_iter)),
        str(type_booster.model_to_string(num_iteration=best_type_iter)),
        best_rank_iter,
        best_type_iter,
    )


@dataclass(frozen=True)
class LearnedRankedChoice:
    """Single top-K ranked output produced by `score_batch_with_learned_bundle`."""

    orig_idx: int
    sku_id: str
    rank: int
    calibrated_prob: float
    raw_margin: float
    predicted_type: str
    type_probs: tuple[float, float, float]


def score_batch_with_learned_bundle(
    batch: DayCandidateBatch,
    bundle: LearnedModelBundle,
    *,
    max_items: int | None = None,
    config: EngineConfig | None = None,
) -> list[LearnedRankedChoice]:
    """Re-rank `DayCandidateBatch` cleanly using the calibrated LightGBM ranker & type model."""
    cfg = config if config is not None else EngineConfig()
    limit = cfg.max_per_store_day if max_items is None else max(0, int(max_items))
    n = len(batch.sku_ids)
    if n == 0 or limit == 0:
        return []

    cal_probs, raw_margins, type_probs = bundle.predict_calibrated_scores(batch.features)
    rows: list[tuple[tuple[float, float, float, int, str], int]] = []
    for i in range(n):
        p_cal = float(cal_probs[i])
        margin = float(raw_margins[i])
        lost = float(batch.expected_lost_units[i])
        sil = int(batch.silent_days[i])
        sku = batch.sku_ids[i]
        # Rank strictly by calibrated hit chance
        # (ties broken by raw margin, lost units, silence, id)
        rows.append(((-p_cal, -margin, -lost, -sil, sku), i))

    rows.sort(key=lambda item: item[0])
    chosen: list[LearnedRankedChoice] = []
    for rnk, (_key, i) in enumerate(rows[:limit], start=1):
        p_cal = min(1.0, max(0.0, float(cal_probs[i])))
        tp_vec = (float(type_probs[i, 0]), float(type_probs[i, 1]), float(type_probs[i, 2]))
        max_tp = max(tp_vec)
        if max_tp >= cfg.learned_type_confidence_min and (
            p_cal >= cfg.filter_min_score_threshold or tp_vec[2] >= cfg.learned_type_confidence_min
        ):
            p_type = TYPE_LABELS[int(np.argmax(type_probs[i]))]
        else:
            p_type = batch.rule_predicted_types[i]
        chosen.append(
            LearnedRankedChoice(
                orig_idx=i,
                sku_id=batch.sku_ids[i],
                rank=rnk,
                calibrated_prob=p_cal,
                raw_margin=float(raw_margins[i]),
                predicted_type=p_type,
                type_probs=tp_vec,
            )
        )
    return chosen
