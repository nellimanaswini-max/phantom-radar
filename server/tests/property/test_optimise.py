"""Property and contract tests for L8 ranking optimiser and decoy control (Prompt 8 T7)."""

from __future__ import annotations

from datetime import date, timedelta

import numpy as np
from engine.config import EngineConfig
from engine.optimise import (
    OptimiseCandidate,
    estimate_p_delisted,
    is_delisted_decoy_signature,
    rank_candidates,
)
from engine.pipeline import run_store_pipeline
from hypothesis import given, settings
from hypothesis import strategies as st


@st.composite
def _candidate_list_strategy(draw: st.DrawFn) -> list[OptimiseCandidate]:
    n = draw(st.integers(min_value=1, max_value=45))
    cands: list[OptimiseCandidate] = []
    for idx in range(n):
        sku_id = f"SKU-{idx:04d}"
        p_ws = draw(st.floats(min_value=0.0, max_value=1.0, allow_nan=False, allow_infinity=False))
        lo = draw(
            st.floats(min_value=-12.0, max_value=120.0, allow_nan=False, allow_infinity=False)
        )
        p_del = draw(
            st.floats(min_value=0.0, max_value=0.95, allow_nan=False, allow_infinity=False)
        )
        lost = draw(
            st.floats(min_value=0.0, max_value=500.0, allow_nan=False, allow_infinity=False)
        )
        sil = draw(st.integers(min_value=0, max_value=90))
        is_decoy_sig = draw(st.booleans())
        pred_type = draw(st.sampled_from(["phantom", "misplaced", "delisted", ""]))
        has_stock = draw(st.booleans())
        is_primary = draw(st.booleans())
        cands.append(
            OptimiseCandidate(
                sku_id=sku_id,
                p_wrong_shelf=p_ws,
                unclipped_log_odds=lo,
                p_delisted=p_del,
                expected_lost_units=lost,
                silent_days=sil,
                is_delisted_decoy=is_decoy_sig,
                predicted_type=pred_type,
                has_stock=has_stock,
                is_primary=is_primary,
                unit_margin=12.5,
                category=None,
            )
        )
    return cands


@given(cands=_candidate_list_strategy())
@settings(max_examples=75, deadline=None)
def test_rank_candidates_invariants(cands: list[OptimiseCandidate]) -> None:
    """Verify budget<=20, determinism, uniqueness, decoy ordering, slot fill, business parity."""
    cfg = EngineConfig()
    res1 = rank_candidates(cands, objective="benchmark", config=cfg)
    res2 = rank_candidates(cands, objective="benchmark", config=cfg)

    # Deterministic and <= 20
    assert res1 == res2
    assert len(res1.choices) <= cfg.max_per_store_day

    # No duplicate ranks or SKUs (total strict order)
    ranks = [c.rank for c in res1.choices]
    assert ranks == list(range(1, len(res1.choices) + 1))
    assert len({c.sku_id for c in res1.choices}) == len(res1.choices)

    # Whenever >= 20 eligible (has_stock) exist, return exactly 20 rows
    eligible = [c for c in cands if c.has_stock]
    if len(eligible) >= cfg.max_per_store_day:
        assert len(res1.choices) == cfg.max_per_store_day
    else:
        assert len(res1.choices) == len(eligible)

    # Predicted-delisted / decoy-signature never outranks any eligible non-delisted item
    non_delisted_skus = {
        c.sku_id for c in eligible if not (c.is_delisted_decoy or c.predicted_type == "delisted")
    }
    if res1.choices:
        seen_decoy = False
        for ch in res1.choices:
            if ch.is_decoy_demoted:
                seen_decoy = True
            else:
                assert not seen_decoy
                assert ch.sku_id in non_delisted_skus

    # Business mode with equal margins and no category caps equals benchmark mode
    biz = rank_candidates(cands, objective="business", category_cap=0, config=cfg)
    assert [c.sku_id for c in biz.choices] == [c.sku_id for c in res1.choices]


@given(
    cands=_candidate_list_strategy(),
    boost_p=st.floats(min_value=0.0, max_value=0.5, allow_nan=False, allow_infinity=False),
    boost_lo=st.floats(min_value=0.0, max_value=20.0, allow_nan=False, allow_infinity=False),
    target_idx=st.integers(min_value=0, max_value=44),
)
@settings(max_examples=75, deadline=None)
def test_raising_score_never_lowers_rank(
    cands: list[OptimiseCandidate],
    boost_p: float,
    boost_lo: float,
    target_idx: int,
) -> None:
    """Monotonicity: raising p_wrong_shelf and/or unclipped_log_odds never lowers an item's rank."""
    eligible_indices = [i for i, c in enumerate(cands) if c.has_stock]
    if not eligible_indices:
        return
    chosen_i = eligible_indices[target_idx % len(eligible_indices)]
    target = cands[chosen_i]
    cfg = EngineConfig()

    before = rank_candidates(cands, objective="benchmark", max_items=len(cands), config=cfg)
    rank_before = next(c.rank for c in before.choices if c.sku_id == target.sku_id)

    boosted = OptimiseCandidate(
        sku_id=target.sku_id,
        p_wrong_shelf=min(1.0, target.p_wrong_shelf + boost_p),
        unclipped_log_odds=(
            (target.unclipped_log_odds or 0.0) + boost_lo
            if target.unclipped_log_odds is not None
            else None
        ),
        p_delisted=target.p_delisted,
        expected_lost_units=target.expected_lost_units,
        silent_days=target.silent_days,
        is_delisted_decoy=target.is_delisted_decoy,
        predicted_type=target.predicted_type,
        has_stock=target.has_stock,
        is_primary=target.is_primary,
        unit_margin=target.unit_margin,
        category=target.category,
    )
    updated = list(cands)
    updated[chosen_i] = boosted
    after = rank_candidates(updated, objective="benchmark", max_items=len(updated), config=cfg)
    rank_after = next(c.rank for c in after.choices if c.sku_id == target.sku_id)

    assert rank_after <= rank_before


def test_unclipped_breaks_saturated_posterior_ties_and_fixed_tie_breakers() -> None:
    """Unclipped evidence breaks float64 1.0 ties; fixed order breaks equal scores."""
    cands = [
        OptimiseCandidate(
            sku_id="SKU-B",
            p_wrong_shelf=1.0,
            unclipped_log_odds=40.0,
            expected_lost_units=20.0,
            silent_days=5,
        ),
        OptimiseCandidate(
            sku_id="SKU-A",
            p_wrong_shelf=1.0,
            unclipped_log_odds=85.0,
            expected_lost_units=20.0,
            silent_days=12,
        ),
        # Exact tie on p_wrong_shelf and log_odds -> break by expected_lost_units desc
        OptimiseCandidate(
            sku_id="SKU-C",
            p_wrong_shelf=0.9,
            unclipped_log_odds=2.197,
            expected_lost_units=15.0,
            silent_days=4,
        ),
        OptimiseCandidate(
            sku_id="SKU-D",
            p_wrong_shelf=0.9,
            unclipped_log_odds=2.197,
            expected_lost_units=10.0,
            silent_days=8,
        ),
        # Tie on lost units too -> silent_days desc, then sku_id asc
        OptimiseCandidate(
            sku_id="SKU-F",
            p_wrong_shelf=0.9,
            unclipped_log_odds=2.197,
            expected_lost_units=10.0,
            silent_days=8,
        ),
    ]
    res = rank_candidates(cands, objective="benchmark")
    assert [c.sku_id for c in res.choices] == ["SKU-A", "SKU-B", "SKU-C", "SKU-D", "SKU-F"]


def test_business_objective_margins_and_category_diversity_cap() -> None:
    """Business mode prioritises margin per check minute and respects category diversity cap."""
    cfg = EngineConfig(business_max_per_category=2, max_per_store_day=4)
    cands = [
        OptimiseCandidate(
            sku_id="BEV-1",
            p_wrong_shelf=0.9,
            unclipped_log_odds=2.2,
            unit_margin=100.0,
            category="Beverages",
        ),
        OptimiseCandidate(
            sku_id="BEV-2",
            p_wrong_shelf=0.88,
            unclipped_log_odds=2.0,
            unit_margin=95.0,
            category="Beverages",
        ),
        OptimiseCandidate(
            sku_id="BEV-3",
            p_wrong_shelf=0.87,
            unclipped_log_odds=1.9,
            unit_margin=90.0,
            category="Beverages",
        ),
        OptimiseCandidate(
            sku_id="SNK-1",
            p_wrong_shelf=0.85,
            unclipped_log_odds=1.7,
            unit_margin=80.0,
            category="Snacks",
        ),
        OptimiseCandidate(
            sku_id="DRY-1",
            p_wrong_shelf=0.80,
            unclipped_log_odds=1.4,
            unit_margin=60.0,
            category="Dairy",
        ),
    ]
    res = rank_candidates(cands, objective="business", config=cfg)
    # BEV-3 is deferred in favor of SNK-1 and DRY-1 because Beverages cap = 2
    assert [c.sku_id for c in res.choices] == ["BEV-1", "BEV-2", "SNK-1", "DRY-1"]


def test_decoy_signature_and_pipeline_demotion() -> None:
    """Delisted signature requires silent >= delist_run_days, flat stock, no replenishment."""
    cfg = EngineConfig(delist_run_days=14, decoy_policy="demote", official_slot_fill=True)
    assert is_delisted_decoy_signature(
        silent_days=14,
        frozen_days=14,
        replenishment_gap=14,
        last_on_hand=10.0,
        config=cfg,
    )
    # Recent stock increase disqualifies decoy signature
    assert not is_delisted_decoy_signature(
        silent_days=14,
        frozen_days=14,
        replenishment_gap=3,
        last_on_hand=10.0,
        config=cfg,
    )
    assert (
        estimate_p_delisted(
            silent_days=14,
            predicted_type="phantom",
            is_delisted_decoy=True,
            config=cfg,
        )
        == 1.0
    )

    # End-to-end mini pipeline: delisted SKU stays below non-delisted stock-ok SKUs
    n_days = 45
    n_skus = 22
    start = date(2026, 5, 1)
    dates = [start + timedelta(days=i) for i in range(n_days)]
    sku_ids = [f"SKU-{i:03d}" for i in range(n_skus)]
    units_sold = np.full((n_skus, n_days), 4.0, dtype=np.float64)
    on_hand = np.full((n_skus, n_days), 25.0, dtype=np.float64)
    recorded = np.ones((n_skus, n_days), dtype=bool)
    # SKU-000 is silent with flat stock for 20 days -> delisted decoy!
    units_sold[0, -20:] = 0.0
    # SKU-001 is silent for 4 days -> true recent phantom!
    units_sold[1, -4:] = 0.0

    res = run_store_pipeline(
        store_id="ST-01",
        dates=dates,
        sku_ids=sku_ids,
        units_sold=units_sold,
        on_hand=on_hand,
        recorded=recorded,
        config=cfg,
        emit_dates=frozenset({dates[-1]}),
    )
    assert len(res.candidates) == 20
    assert res.candidates[0].sku_id == "SKU-001"
    assert "SKU-000" not in {c.sku_id for c in res.candidates}
    assert res.decoys_in_top_20_total == 0
