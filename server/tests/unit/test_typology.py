"""Unit tests for L4 feature registry, L7 typology, and template-only reasons."""

from __future__ import annotations

import logging
from datetime import date, timedelta
from typing import Any

import numpy as np
import pytest
from engine.config import EngineConfig
from engine.demand import ChainSignalAccumulator
from engine.features import (
    FEATURE_REGISTRY,
    build_store_feature_context,
    extract_candidate_features,
)
from engine.pipeline import run_store_pipeline
from engine.reasons import build_reason
from engine.typology import classify_candidate


def _base_dates(n_days: int = 40) -> list[date]:
    start = date(2026, 5, 1)
    return [start + timedelta(days=i) for i in range(n_days)]


@pytest.mark.parametrize(
    ("expected_type", "evidence"),
    [
        # phantom (>= 3 cases)
        (
            "phantom",
            {
                "days_silent_recorded": 4,
                "last_on_hand": 10.0,
                "expected_daily": 2.5,
                "expected_lost_units": 10.0,
                "posterior_phantom": 0.91,
                "recorded_ratio": 1.0,
            },
        ),
        (
            "phantom",
            {
                "days_silent_recorded": 7,
                "last_on_hand": 6.0,
                "expected_daily": 1.2,
                "expected_lost_units": 8.4,
                "posterior_phantom": 0.78,
                "frozen_stock": True,
                "replenishment_gap": 14,
                "recorded_ratio": 1.0,
            },
        ),
        (
            "phantom",
            {
                "days_silent_recorded": 3,
                "last_on_hand": 14.0,
                "expected_daily": 3.0,
                "expected_lost_units": 9.0,
                "posterior_phantom": 0.88,
                "promotion_overlap": 0.67,
                "peer_store_sales_ratio": 0.98,
                "chain_wide_trend": 1.02,
            },
        ),
        # misplaced (>= 3 cases, always hypothesis)
        (
            "misplaced",
            {
                "days_silent_recorded": 4,
                "last_on_hand": 8.0,
                "expected_daily": 1.8,
                "expected_lost_units": 7.2,
                "posterior_phantom": 0.65,
                "sibling_substitute_uplift": 0.30,
            },
        ),
        (
            "misplaced",
            {
                "days_silent_recorded": 6,
                "last_on_hand": 12.0,
                "expected_daily": 2.0,
                "expected_lost_units": 12.0,
                "posterior_phantom": 0.82,
                "sibling_substitute_uplift": 0.55,
            },
        ),
        (
            "misplaced",
            {
                "days_silent_recorded": 5,
                "last_on_hand": 5.0,
                "expected_daily": 1.1,
                "expected_lost_units": 5.5,
                "posterior_phantom": 0.45,
                "sibling_substitute_uplift": 0.80,
                "peer_store_sales_ratio": 0.90,
            },
        ),
        # delisted_or_range (>= 3 cases)
        (
            "delisted_or_range",
            {
                "days_silent_recorded": 5,
                "last_on_hand": 7.0,
                "expected_daily": 1.5,
                "posterior_phantom": 0.72,
                "peer_store_sales_ratio": 0.0,
            },
        ),
        (
            "delisted_or_range",
            {
                "days_silent_recorded": 8,
                "last_on_hand": 4.0,
                "expected_daily": 2.2,
                "posterior_phantom": 0.95,
                "peer_store_sales_ratio": 0.02,
            },
        ),
        (
            "delisted_or_range",
            {
                "days_silent_recorded": 12,
                "last_on_hand": 9.0,
                "expected_daily": 0.8,
                "posterior_phantom": 0.60,
                "peer_store_sales_ratio": 0.04,
            },
        ),
        # demand_drop (>= 3 cases)
        (
            "demand_drop",
            {
                "days_silent_recorded": 4,
                "last_on_hand": 6.0,
                "expected_daily": 1.4,
                "posterior_phantom": 0.55,
                "chain_wide_trend": 0.42,
            },
        ),
        (
            "demand_drop",
            {
                "days_silent_recorded": 6,
                "last_on_hand": 10.0,
                "expected_daily": 1.0,
                "posterior_phantom": 0.70,
                "chain_wide_trend": 0.58,
                "peer_store_sales_ratio": 0.50,
            },
        ),
        (
            "demand_drop",
            {
                "days_silent_recorded": 3,
                "last_on_hand": 5.0,
                "expected_daily": 0.9,
                "posterior_phantom": 0.40,
                "peer_store_sales_ratio": 0.35,
            },
        ),
        # data_gap (>= 3 cases)
        (
            "data_gap",
            {
                "recorded_ratio": 0.0,
                "missing_days_window": 7,
                "days_silent_recorded": 2,
                "last_on_hand": 8.0,
                "expected_daily": 1.5,
                "posterior_phantom": 0.50,
            },
        ),
        (
            "data_gap",
            {
                "recorded_ratio": 0.29,
                "missing_days_window": 5,
                "days_silent_recorded": 3,
                "last_on_hand": 6.0,
                "expected_daily": 2.0,
                "posterior_phantom": 0.60,
            },
        ),
        (
            "data_gap",
            {
                "recorded_ratio": 0.43,
                "missing_days_window": 4,
                "days_silent_recorded": 4,
                "last_on_hand": 11.0,
                "expected_daily": 1.1,
                "posterior_phantom": 0.55,
            },
        ),
        # insufficient_evidence (>= 3 cases)
        (
            "insufficient_evidence",
            {
                "abstain": True,
                "days_silent_recorded": 3,
                "expected_daily": 1.0,
                "last_on_hand": 5.0,
                "posterior_phantom": 0.50,
            },
        ),
        (
            "insufficient_evidence",
            {
                "days_silent_recorded": 1,
                "last_on_hand": 6.0,
                "expected_daily": 2.0,
                "posterior_phantom": 0.30,
            },
        ),
        (
            "insufficient_evidence",
            {
                "days_silent_recorded": 5,
                "last_on_hand": 6.0,
                "expected_daily": 0.08,
                "posterior_phantom": 0.30,
            },
        ),
        (
            "insufficient_evidence",
            {
                "days_silent_recorded": 4,
                "last_on_hand": 0.0,
                "expected_daily": 3.0,
                "posterior_phantom": 0.005,
            },
        ),
    ],
)
def test_typology_six_types_min_three_cases_and_recomputable_reasons(
    expected_type: str,
    evidence: dict[str, Any],
) -> None:
    """Each of the 6 types has >= 3 synthetic cases and template-only recomputable reasons."""
    cfg = EngineConfig()
    decision = classify_candidate(evidence, config=cfg)
    assert decision.candidate_type == expected_type
    assert decision.is_hypothesis is (expected_type == "misplaced")
    assert decision.trigger_evidence

    stored_evidence = dict(evidence)
    stored_evidence["trigger_evidence"] = decision.trigger_evidence
    stored_evidence["is_hypothesis"] = decision.is_hypothesis

    reason_1 = build_reason(decision.candidate_type, stored_evidence, config=cfg)
    reason_2 = build_reason(decision.candidate_type, stored_evidence, config=cfg)
    assert reason_1 == reason_2
    assert "\n" not in reason_1 and "\r" not in reason_1
    assert 1 <= len(reason_1) <= cfg.reason_max_chars
    if expected_type == "misplaced":
        assert "Hypothesis (misplaced)" in reason_1


@pytest.mark.parametrize(
    "unknown_evidence",
    [
        {},
        {"days_silent_recorded": 5},
        {"days_silent_recorded": "five", "last_on_hand": 8.0},
        {
            "days_silent_recorded": 4,
            "last_on_hand": float("nan"),
            "expected_daily": 2.0,
            "posterior_phantom": 0.8,
        },
        {
            "days_silent_recorded": 4,
            "last_on_hand": 8.0,
            "expected_daily": 2.0,
            "posterior_phantom": 0.10,
        },
        {"unknown_signal": 999.0},
    ],
)
def test_unknown_situations_return_insufficient_evidence(
    unknown_evidence: dict[str, Any],
) -> None:
    """Missing, non-finite, sub-floor, or unrecognised situations return `insufficient_evidence`."""
    cfg = EngineConfig()
    decision = classify_candidate(unknown_evidence, config=cfg)
    assert decision.candidate_type == "insufficient_evidence"
    assert not decision.is_hypothesis
    reason = build_reason(decision.candidate_type, unknown_evidence, config=cfg)
    assert len(reason) <= cfg.reason_max_chars
    assert "Insufficient evidence" in reason


def test_reason_rejects_unknown_type_template() -> None:
    """Reasons must come strictly from registered templates, never free text."""
    with pytest.raises(ValueError, match="Unsupported candidate_type"):
        build_reason("free_text_made_up", {"days_silent_recorded": 3})


def test_disabled_features_are_logged_and_never_faked(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Features whose input columns are missing are disabled, omitted, and logged."""
    cfg = EngineConfig()
    dates = _base_dates(20)
    sku_ids = ["SKU_A", "SKU_B"]
    sales = np.full((2, 20), 2.0, dtype=np.float64)
    sales[0, 15:] = 0.0
    rec = np.ones((2, 20), dtype=bool)

    with caplog.at_level(logging.INFO, logger="engine.features"):
        ctx = build_store_feature_context(
            dates=dates,
            sku_ids=sku_ids,
            units_sold=sales,
            on_hand=None,
            recorded=rec,
            on_promo=None,
            chain_signals=None,
            sku_categories=None,
            config=cfg,
            log_disabled=True,
        )
    feat_res = extract_candidate_features(
        ctx=ctx,
        sku_idx=0,
        day_idx=19,
        silent_days=4,
        expected_daily=2.0,
        expected_lost_units=8.0,
        last_on_hand=float("nan"),
        posterior_phantom=0.80,
    )

    expected_disabled = {
        "days_of_cover",
        "peer_store_sales_ratio",
        "chain_wide_trend",
        "frozen_stock",
        "replenishment_gap",
        "promotion_overlap",
        "sibling_substitute_uplift",
    }
    assert expected_disabled.issubset(feat_res.disabled_features.keys())
    for feat_name in expected_disabled:
        assert feat_name not in feat_res.values
        assert f"Evidence feature disabled ({feat_name})" in caplog.text

    # Confirm all 9 required features are registered in FEATURE_REGISTRY
    assert {
        "days_silent_recorded",
        "expected_lost_units",
        "days_of_cover",
        "peer_store_sales_ratio",
        "chain_wide_trend",
        "frozen_stock",
        "replenishment_gap",
        "promotion_overlap",
        "sibling_substitute_uplift",
    }.issubset(FEATURE_REGISTRY.keys())


def test_pipeline_end_to_end_reasons_recompute_from_stored_evidence() -> None:
    """Pipeline candidates with category & peer signals yield recomputable reasons and features."""
    cfg = EngineConfig()
    n_days = 42
    dates = _base_dates(n_days)
    sku_ids = ["SKU_PHANTOM", "SKU_SIBLING_A", "SKU_SIBLING_B", "SKU_DELIST"]
    cats = ["Dairy", "Dairy", "Snacks", "Beverages"]

    sales_main = np.full((4, n_days), 2.0, dtype=np.float64)
    oh_main = np.full((4, n_days), 12.0, dtype=np.float64)
    rec_main = np.ones((4, n_days), dtype=bool)
    promo_main = np.zeros((4, n_days), dtype=bool)

    # SKU_PHANTOM: goes silent days 34..40 with frozen stock=9 and high sibling SKU_SIBLING_A uplift
    sales_main[0, 34:41] = 0.0
    oh_main[0, 34:41] = 9.0
    promo_main[0, 35:38] = True
    # Raise Dairy sibling SKU_SIBLING_A recent sales cleanly so misplaced hypothesis fires too
    sales_main[1, 35:41] = 6.0

    # SKU_DELIST: goes silent everywhere (store + peer) on days 34..40
    sales_main[3, 34:41] = 0.0
    oh_main[3, 34:41] = 8.0

    sales_peer = np.full((4, n_days), 2.0, dtype=np.float64)
    sales_peer[3, 34:41] = 0.0
    oh_peer = np.full((4, n_days), 12.0, dtype=np.float64)
    rec_peer = np.ones((4, n_days), dtype=bool)

    acc = ChainSignalAccumulator(dates=dates, sku_ids=sku_ids, config=cfg)
    acc.add_store(
        store_format="Urban",
        units_sold=sales_main,
        on_hand=oh_main,
        recorded=rec_main,
    )
    acc.add_store(
        store_format="Urban",
        units_sold=sales_peer,
        on_hand=oh_peer,
        recorded=rec_peer,
    )
    chain = acc.build()

    res = run_store_pipeline(
        store_id="S001",
        dates=dates,
        sku_ids=sku_ids,
        units_sold=sales_main,
        on_hand=oh_main,
        recorded=rec_main,
        on_promo=promo_main,
        store_format="Urban",
        chain_signals=chain,
        sku_categories=cats,
        config=cfg,
    )

    assert len(res.candidates) > 0
    seen_types: set[str] = set()
    for cand in res.candidates:
        seen_types.add(cand.candidate_type)
        assert cand.reason == build_reason(cand.candidate_type, cand.evidence, config=cfg)
        assert "\n" not in cand.reason
        assert len(cand.reason) <= cfg.reason_max_chars
        assert "trigger_evidence" in cand.evidence

    assert "delisted_or_range" in seen_types
    assert "misplaced" in seen_types
