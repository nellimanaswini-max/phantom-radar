"""Pure L7 typology classifier using measured L4 evidence features."""

from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from engine.config import EngineConfig

OFFICIAL_PREDICTED_TYPES = frozenset({"phantom", "misplaced", "delisted", ""})


def to_official_predicted_type(candidate_type: str) -> str:
    """Map internal L7 typology values to official `evaluate.py` `predicted_type` values."""
    normalized = candidate_type.strip().lower()
    if normalized == "phantom":
        return "phantom"
    if normalized == "misplaced":
        return "misplaced"
    if normalized in {"delisted", "delisted_or_range"}:
        return "delisted"
    return ""


@dataclass(frozen=True)
class TypologyDecision:
    """Classification outcome with measured triggering evidence."""

    candidate_type: str
    is_hypothesis: bool
    rule_id: str
    trigger_evidence: dict[str, Any]


def _as_float(val: Any) -> float | None:
    if isinstance(val, bool) or not isinstance(val, (int, float)):
        return None
    f = float(val)
    return f if math.isfinite(f) else None


def _as_int(val: Any) -> int | None:
    if isinstance(val, bool):
        return None
    if isinstance(val, int):
        return val
    if isinstance(val, float) and math.isfinite(val):
        return int(val)
    return None


def classify_candidate(
    evidence: Mapping[str, Any],
    *,
    config: EngineConfig | None = None,
) -> TypologyDecision:
    """Classify one candidate solely from measured `evidence` values.

    Returns one of:
    - `phantom`
    - `misplaced` (always labelled a hypothesis via `is_hypothesis=True`)
    - `delisted_or_range`
    - `demand_drop`
    - `data_gap`
    - `insufficient_evidence` (fallback for unknown, abstained, or below-floor inputs)
    """
    cfg = config if config is not None else EngineConfig()

    silent = _as_int(evidence.get("days_silent_recorded"))
    exp_daily = _as_float(evidence.get("expected_daily"))
    lost_units = _as_float(evidence.get("expected_lost_units"))
    last_oh = _as_float(evidence.get("last_on_hand"))
    posterior = _as_float(evidence.get("posterior_phantom"))
    rec_ratio = _as_float(evidence.get("recorded_ratio"))
    missing_win = _as_int(evidence.get("missing_days_window"))
    peer_ratio = _as_float(evidence.get("peer_store_sales_ratio"))
    chain_trend = _as_float(evidence.get("chain_wide_trend"))
    sibling_uplift = _as_float(evidence.get("sibling_substitute_uplift"))
    frozen_stock = evidence.get("frozen_stock") is True
    abstain_flag = evidence.get("abstain") is True

    # 1. Cold-start abstain must never emit phantom
    if abstain_flag:
        trig: dict[str, Any] = {"abstain": True}
        if silent is not None:
            trig["days_silent_recorded"] = silent
        if exp_daily is not None:
            trig["expected_daily"] = exp_daily
        return TypologyDecision(
            candidate_type="insufficient_evidence",
            is_hypothesis=False,
            rule_id="rule_cold_start_abstain",
            trigger_evidence=trig,
        )

    # 2. Data gap when recent window has too many unrecorded days
    if rec_ratio is not None and rec_ratio < cfg.typology_min_recorded_ratio:
        return TypologyDecision(
            candidate_type="data_gap",
            is_hypothesis=False,
            rule_id="rule_low_recorded_coverage",
            trigger_evidence={
                "recorded_ratio": rec_ratio,
                "missing_days_window": missing_win if missing_win is not None else 0,
                "days_silent_recorded": silent if silent is not None else 0,
            },
        )

    # 3. Missing core evidence or zero/negative stock or below detectability floor
    if silent is None or exp_daily is None or posterior is None or last_oh is None:
        partial: dict[str, Any] = {}
        if silent is not None:
            partial["days_silent_recorded"] = silent
        if exp_daily is not None:
            partial["expected_daily"] = exp_daily
        if last_oh is not None:
            partial["last_on_hand"] = last_oh
        if posterior is not None:
            partial["posterior_phantom"] = posterior
        return TypologyDecision(
            candidate_type="insufficient_evidence",
            is_hypothesis=False,
            rule_id="rule_missing_core_evidence",
            trigger_evidence=partial,
        )

    if last_oh <= 0.0:
        return TypologyDecision(
            candidate_type="insufficient_evidence",
            is_hypothesis=False,
            rule_id="rule_non_positive_stock",
            trigger_evidence={
                "last_on_hand": last_oh,
                "days_silent_recorded": silent,
                "expected_daily": exp_daily,
            },
        )

    if silent < cfg.min_silent_days or exp_daily < cfg.min_expected_daily_rate:
        return TypologyDecision(
            candidate_type="insufficient_evidence",
            is_hypothesis=False,
            rule_id="rule_below_detectability_floor",
            trigger_evidence={
                "days_silent_recorded": silent,
                "expected_daily": exp_daily,
                "posterior_phantom": posterior,
            },
        )

    # 4. Chain-wide delist / range reset: peers stopped selling too
    if (
        peer_ratio is not None
        and peer_ratio <= cfg.typology_delisted_peer_max_ratio
        and silent >= cfg.typology_delisted_min_silent_days
    ):
        return TypologyDecision(
            candidate_type="delisted_or_range",
            is_hypothesis=False,
            rule_id="rule_peer_collapse_delist",
            trigger_evidence={
                "peer_store_sales_ratio": peer_ratio,
                "days_silent_recorded": silent,
                "expected_daily": exp_daily,
                "last_on_hand": last_oh,
            },
        )

    # 5. Broad demand drop across chain or peer network
    chain_dropped = chain_trend is not None and chain_trend <= cfg.typology_demand_drop_chain_max
    peer_soft_drop = (
        peer_ratio is not None
        and peer_ratio <= cfg.typology_demand_drop_peer_max
        and posterior < cfg.typology_high_phantom_posterior
    )
    if chain_dropped or peer_soft_drop:
        drop_trig: dict[str, Any] = {
            "days_silent_recorded": silent,
            "expected_daily": exp_daily,
            "posterior_phantom": posterior,
        }
        if chain_trend is not None:
            drop_trig["chain_wide_trend"] = chain_trend
        if peer_ratio is not None:
            drop_trig["peer_store_sales_ratio"] = peer_ratio
        return TypologyDecision(
            candidate_type="demand_drop",
            is_hypothesis=False,
            rule_id="rule_macro_demand_drop",
            trigger_evidence=drop_trig,
        )

    # 6. Misplaced hypothesis: only if category column is enabled and sibling uplift fires
    if (
        sibling_uplift is not None
        and sibling_uplift >= cfg.typology_sibling_uplift_min
        and posterior >= cfg.filter_min_score_threshold
    ):
        return TypologyDecision(
            candidate_type="misplaced",
            is_hypothesis=True,
            rule_id="rule_sibling_substitute_uplift_hypothesis",
            trigger_evidence={
                "sibling_substitute_uplift": sibling_uplift,
                "days_silent_recorded": silent,
                "last_on_hand": last_oh,
                "expected_daily": exp_daily,
                "posterior_phantom": posterior,
            },
        )

    # 7. Store-local phantom stock-out
    if posterior >= cfg.filter_min_score_threshold:
        phantom_trig: dict[str, Any] = {
            "days_silent_recorded": silent,
            "last_on_hand": last_oh,
            "expected_daily": exp_daily,
            "expected_lost_units": lost_units
            if lost_units is not None
            else round(exp_daily * silent, 2),
            "posterior_phantom": posterior,
        }
        if frozen_stock:
            phantom_trig["frozen_stock"] = True
        rep_gap = _as_int(evidence.get("replenishment_gap"))
        if rep_gap is not None:
            phantom_trig["replenishment_gap"] = rep_gap
        promo_ov = _as_float(evidence.get("promotion_overlap"))
        if promo_ov is not None and promo_ov > 0.0:
            phantom_trig["promotion_overlap"] = promo_ov
        return TypologyDecision(
            candidate_type="phantom",
            is_hypothesis=False,
            rule_id="rule_phantom_local_silence",
            trigger_evidence=phantom_trig,
        )

    # Fallback: suspicion posterior below listing floor
    return TypologyDecision(
        candidate_type="insufficient_evidence",
        is_hypothesis=False,
        rule_id="rule_posterior_below_threshold",
        trigger_evidence={
            "days_silent_recorded": silent,
            "expected_daily": exp_daily,
            "posterior_phantom": posterior,
        },
    )
