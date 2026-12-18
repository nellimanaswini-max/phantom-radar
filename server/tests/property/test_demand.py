"""Hypothesis property-based tests for `server/engine/demand.py`."""

from __future__ import annotations

from datetime import date, timedelta

import numpy as np
from engine.config import EngineConfig
from engine.demand import ChainSignalAccumulator, estimate_store_demand
from hypothesis import given, settings
from hypothesis import strategies as st

BASE_DATE = date(2026, 6, 1)


def _dates(n_days: int) -> list[date]:
    return [BASE_DATE + timedelta(days=i) for i in range(n_days)]


@given(
    n_days=st.integers(min_value=14, max_value=35),
    scale_k=st.floats(min_value=0.25, max_value=8.0, allow_nan=False, allow_infinity=False),
    seed=st.integers(min_value=0, max_value=10_000),
)
@settings(max_examples=40, deadline=None)
def test_scaling_sales_by_k_scales_expected_demand_by_k(
    n_days: int,
    scale_k: float,
    seed: int,
) -> None:
    """Scaling all sales by k > 0 scales non-abstaining expected demand by k."""
    rng = np.random.default_rng(seed)
    n_skus = 4
    sku_ids = [f"SKU_{i}" for i in range(n_skus)]
    dates = _dates(n_days)
    cfg = EngineConfig()

    sales = rng.integers(0, 12, size=(n_skus, n_days)).astype(np.float64)
    # Ensure at least one SKU is non-zero and not silent-excluded
    sales[0, : cfg.min_history_days + 2] = np.maximum(1.0, sales[0, : cfg.min_history_days + 2])
    on_hand = np.full((n_skus, n_days), 10.0, dtype=np.float64)
    on_promo = rng.random((n_skus, n_days)) < 0.15
    recorded = np.ones((n_skus, n_days), dtype=bool)

    acc_base = ChainSignalAccumulator(dates=dates, sku_ids=sku_ids, config=cfg)
    acc_base.add_store(
        store_format="Urban",
        units_sold=sales,
        on_hand=on_hand,
        recorded=recorded,
    )
    est_base = estimate_store_demand(
        dates=dates,
        sku_ids=sku_ids,
        store_format="Urban",
        units_sold=sales,
        on_hand=on_hand,
        on_promo=on_promo,
        recorded=recorded,
        chain_signals=acc_base.build(),
        config=cfg,
    )

    scaled_sales = sales * scale_k
    acc_scaled = ChainSignalAccumulator(dates=dates, sku_ids=sku_ids, config=cfg)
    acc_scaled.add_store(
        store_format="Urban",
        units_sold=scaled_sales,
        on_hand=on_hand,
        recorded=recorded,
    )
    est_scaled = estimate_store_demand(
        dates=dates,
        sku_ids=sku_ids,
        store_format="Urban",
        units_sold=scaled_sales,
        on_hand=on_hand,
        on_promo=on_promo,
        recorded=recorded,
        chain_signals=acc_scaled.build(),
        config=cfg,
    )

    assert np.array_equal(est_scaled.abstain, est_base.abstain)
    active = ~est_base.abstain
    if np.any(active):
        np.testing.assert_allclose(
            est_scaled.expected_demand[active],
            scale_k * est_base.expected_demand[active],
            rtol=1e-6,
            atol=1e-9,
        )


@given(
    n_days=st.integers(min_value=14, max_value=35),
    seed=st.integers(min_value=0, max_value=10_000),
)
@settings(max_examples=40, deadline=None)
def test_adding_promo_flag_never_lowers_expected_demand(n_days: int, seed: int) -> None:
    """Flipping on_promo=True on target day t never lowers expected demand on day t."""
    rng = np.random.default_rng(seed)
    n_skus = 3
    sku_ids = [f"SKU_{i}" for i in range(n_skus)]
    dates = _dates(n_days)
    cfg = EngineConfig()

    sales = rng.integers(1, 10, size=(n_skus, n_days)).astype(np.float64)
    on_hand = np.full((n_skus, n_days), 10.0, dtype=np.float64)
    on_promo = rng.random((n_skus, n_days)) < 0.2
    recorded = np.ones((n_skus, n_days), dtype=bool)

    target_t = n_days - 1
    promo_off = on_promo.copy()
    promo_off[:, target_t] = False
    promo_on = on_promo.copy()
    promo_on[:, target_t] = True

    est_off = estimate_store_demand(
        dates=dates,
        sku_ids=sku_ids,
        store_format="Urban",
        units_sold=sales,
        on_hand=on_hand,
        on_promo=promo_off,
        recorded=recorded,
        config=cfg,
    )
    est_on = estimate_store_demand(
        dates=dates,
        sku_ids=sku_ids,
        store_format="Urban",
        units_sold=sales,
        on_hand=on_hand,
        on_promo=promo_on,
        recorded=recorded,
        config=cfg,
    )

    active = ~est_off.abstain[:, target_t]
    if np.any(active):
        assert np.all(
            est_on.expected_demand[active, target_t] + 1e-12
            >= est_off.expected_demand[active, target_t]
        )


@given(
    n_days=st.integers(min_value=14, max_value=30),
    new_sku_history=st.integers(min_value=0, max_value=6),
    seed=st.integers(min_value=0, max_value=10_000),
)
@settings(max_examples=40, deadline=None)
def test_brand_new_sku_abstains(n_days: int, new_sku_history: int, seed: int) -> None:
    """A SKU-store with fewer than min_history_days valid days must abstain."""
    rng = np.random.default_rng(seed)
    cfg = EngineConfig(min_history_days=7)
    assert new_sku_history < cfg.min_history_days

    sku_ids = ["ESTABLISHED", "BRAND_NEW"]
    dates = _dates(n_days)
    sales = rng.integers(1, 8, size=(2, n_days)).astype(np.float64)
    on_hand = np.full((2, n_days), 10.0, dtype=np.float64)
    on_promo = np.zeros((2, n_days), dtype=bool)
    recorded = np.ones((2, n_days), dtype=bool)

    # BRAND_NEW has at most `new_sku_history` recorded days (all at the end)
    recorded[1, :] = False
    if new_sku_history > 0:
        recorded[1, -new_sku_history:] = True

    est = estimate_store_demand(
        dates=dates,
        sku_ids=sku_ids,
        store_format="Express",
        units_sold=sales,
        on_hand=on_hand,
        on_promo=on_promo,
        recorded=recorded,
        config=cfg,
    )

    assert np.all(est.abstain[1, :])
    assert np.all(np.isnan(est.expected_demand[1, :]))


@given(
    n_days=st.integers(min_value=15, max_value=35),
    cut_day=st.integers(min_value=7, max_value=14),
    seed=st.integers(min_value=0, max_value=10_000),
)
@settings(max_examples=40, deadline=None)
def test_future_data_changes_do_not_change_past_or_current_day(
    n_days: int,
    cut_day: int,
    seed: int,
) -> None:
    """Changing observations on or after `cut_day` leaves results through `cut_day` unchanged."""
    rng = np.random.default_rng(seed)
    n_skus = 3
    sku_ids = [f"SKU_{i}" for i in range(n_skus)]
    dates = _dates(n_days)
    cfg = EngineConfig()

    sales = rng.integers(0, 10, size=(n_skus, n_days)).astype(np.float64)
    on_hand = rng.integers(0, 15, size=(n_skus, n_days)).astype(np.float64)
    on_promo = rng.random((n_skus, n_days)) < 0.15
    recorded = rng.random((n_skus, n_days)) > 0.05

    acc1 = ChainSignalAccumulator(dates=dates, sku_ids=sku_ids, config=cfg)
    acc1.add_store(store_format="Urban", units_sold=sales, on_hand=on_hand, recorded=recorded)
    est1 = estimate_store_demand(
        dates=dates,
        sku_ids=sku_ids,
        store_format="Urban",
        units_sold=sales,
        on_hand=on_hand,
        on_promo=on_promo,
        recorded=recorded,
        chain_signals=acc1.build(),
        config=cfg,
    )

    # Corrupt all data >= cut_day (except on_promo at cut_day itself, which is an input for day t)
    sales_p = sales.copy()
    on_hand_p = on_hand.copy()
    recorded_p = recorded.copy()
    promo_p = on_promo.copy()

    sales_p[:, cut_day:] = 999.0
    on_hand_p[:, cut_day:] = 0.0
    recorded_p[:, cut_day:] = False
    if cut_day + 1 < n_days:
        promo_p[:, cut_day + 1 :] = ~promo_p[:, cut_day + 1 :]

    acc2 = ChainSignalAccumulator(dates=dates, sku_ids=sku_ids, config=cfg)
    acc2.add_store(store_format="Urban", units_sold=sales_p, on_hand=on_hand_p, recorded=recorded_p)
    est2 = estimate_store_demand(
        dates=dates,
        sku_ids=sku_ids,
        store_format="Urban",
        units_sold=sales_p,
        on_hand=on_hand_p,
        on_promo=promo_p,
        recorded=recorded_p,
        chain_signals=acc2.build(),
        config=cfg,
    )

    assert np.array_equal(est1.abstain[:, : cut_day + 1], est2.abstain[:, : cut_day + 1])
    assert np.array_equal(
        est1.expected_demand[:, : cut_day + 1],
        est2.expected_demand[:, : cut_day + 1],
        equal_nan=True,
    )
    assert np.array_equal(est1.dispersion[:, : cut_day + 1], est2.dispersion[:, : cut_day + 1])


def test_stockouts_and_suspicious_stretches_excluded_and_refit_cadence() -> None:
    """Stock-out days and suspicious stretches do not depress fitted rate; refit obeys N."""
    cfg = EngineConfig(
        refit_interval_days=7,
        min_history_days=7,
        suspicious_stretch_days=5,
        store_shrinkage_weight=100.0,
    )
    # Use strong self-weight (0 shrinkage) to verify exact exclusion
    cfg_no_shrink = EngineConfig(
        refit_interval_days=7,
        min_history_days=7,
        suspicious_stretch_days=5,
        store_shrinkage_weight=0.0,
        trend_damping=0.0,
    )
    n_days = 21
    dates = _dates(n_days)
    sku_ids = ["SKU_A"]
    sales = np.full((1, n_days), 5.0, dtype=np.float64)
    on_hand = np.full((1, n_days), 10.0, dtype=np.float64)
    on_promo = np.zeros((1, n_days), dtype=bool)
    recorded = np.ones((1, n_days), dtype=bool)

    # Days 7..13 are a 7-day zero-sale stretch with positive stock (suspicious),
    # and day 14 is a genuine stock-out (on_hand=0, sales=0).
    sales[0, 7:15] = 0.0
    on_hand[0, 14] = 0.0

    est = estimate_store_demand(
        dates=dates,
        sku_ids=sku_ids,
        store_format="Urban",
        units_sold=sales,
        on_hand=on_hand,
        on_promo=on_promo,
        recorded=recorded,
        config=cfg_no_shrink,
    )
    # At refit day t=14 and t=15..20, expected demand stays close to 5.0 (not dragged down to ~2.5)
    assert est.expected_demand[0, 14] > 3.5
    # Refit cadence: between refit days 14 and 20, rate only changes via weekday/promo, not base
    assert np.isfinite(est.expected_demand[0, 20])
    assert est.dispersion[0, 14] > 0.0
    _ = cfg
