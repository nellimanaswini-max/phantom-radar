"""Mandatory Prompt 6 tests: causality, incremental==replay, no-record, zero-stock."""

from __future__ import annotations

from datetime import date, timedelta

import numpy as np
from engine.config import EngineConfig
from engine.demand import ChainSignalAccumulator, estimate_store_demand
from engine.filter import FilterDayState, init_filter_state, run_filter_replay, step_filter_day
from engine.pipeline import run_store_incremental_step, run_store_pipeline


def _make_synthetic_panel(
    *,
    seed: int,
    n_skus: int = 12,
    n_days: int = 45,
) -> tuple[
    list[date],
    list[str],
    np.ndarray,
    np.ndarray,
    np.ndarray,
    np.ndarray,
]:
    rng = np.random.default_rng(seed)
    start = date(2026, 1, 1)
    dates = [start + timedelta(days=i) for i in range(n_days)]
    sku_ids = [f"SKU_{i:03d}" for i in range(n_skus)]

    base_rates = rng.uniform(0.3, 4.5, size=(n_skus, 1))
    sales = rng.poisson(lam=np.repeat(base_rates, n_days, axis=1)).astype(np.float64)
    on_hand = rng.integers(3, 25, size=(n_skus, n_days)).astype(np.float64)
    recorded = rng.random(size=(n_skus, n_days)) > 0.05
    on_promo = rng.random(size=(n_skus, n_days)) < 0.12

    # Inject phantom-like silent streaks and genuine stock-outs
    for s in range(0, n_skus, 3):
        onset = int(rng.integers(14, max(15, n_days - 10)))
        end = min(n_days, onset + int(rng.integers(4, 9)))
        sales[s, onset:end] = 0.0
        on_hand[s, onset:end] = 9.0
        recorded[s, onset:end] = True
    for s in range(1, n_skus, 4):
        so = int(rng.integers(12, max(13, n_days - 5)))
        sales[s, so : min(n_days, so + 3)] = 0.0
        on_hand[s, so : min(n_days, so + 3)] = 0.0
        recorded[s, so : min(n_days, so + 3)] = True

    sales[~recorded] = np.nan
    on_hand[~recorded] = np.nan
    return dates, sku_ids, sales, on_hand, recorded, on_promo


def test_causality_future_perturbation_leaves_day_t_list_unchanged() -> None:
    """For many random days and seeds, perturbing all data >= t leaves day-t list unchanged."""
    cfg = EngineConfig()
    for seed in range(10):
        dates, sku_ids, sales_a, oh_a, rec_a, promo_a = _make_synthetic_panel(
            seed=100 + seed,
            n_skus=14,
            n_days=42,
        )
        dates2, sku2, sales_peer_a, oh_peer_a, rec_peer_a, _ = _make_synthetic_panel(
            seed=200 + seed,
            n_skus=14,
            n_days=42,
        )
        assert dates == dates2 and sku_ids == sku2

        acc_a = ChainSignalAccumulator(dates=dates, sku_ids=sku_ids, config=cfg)
        acc_a.add_store(
            store_format="standard",
            units_sold=sales_a,
            on_hand=oh_a,
            recorded=rec_a,
        )
        acc_a.add_store(
            store_format="standard",
            units_sold=sales_peer_a,
            on_hand=oh_peer_a,
            recorded=rec_peer_a,
        )
        chain_a = acc_a.build()
        res_a = run_store_pipeline(
            store_id="S_CAUSAL",
            dates=dates,
            sku_ids=sku_ids,
            units_sold=sales_a,
            on_hand=oh_a,
            recorded=rec_a,
            on_promo=promo_a,
            store_format="standard",
            chain_signals=chain_a,
            config=cfg,
        )

        rng = np.random.default_rng(500 + seed)
        target_indices = rng.choice(np.arange(10, len(dates)), size=4, replace=False)
        for t_idx in target_indices.tolist():
            target_date = dates[t_idx]
            sales_b = sales_a.copy()
            oh_b = oh_a.copy()
            rec_b = rec_a.copy()
            promo_b = promo_a.copy()

            # Wildly perturb all observations >= t_idx and future calendar promo > t_idx
            sales_b[:, t_idx:] = rng.choice(
                [0.0, 500.0, -3.0, np.nan], size=sales_b[:, t_idx:].shape
            )
            oh_b[:, t_idx:] = rng.choice([0.0, 120.0, np.nan], size=oh_b[:, t_idx:].shape)
            rec_b[:, t_idx:] = rng.random(size=rec_b[:, t_idx:].shape) > 0.3
            if t_idx + 1 < len(dates):
                promo_b[:, t_idx + 1 :] = ~promo_b[:, t_idx + 1 :]
            sales_b[~rec_b] = np.nan
            oh_b[~rec_b] = np.nan

            sales_peer_b = sales_peer_a.copy()
            oh_peer_b = oh_peer_a.copy()
            rec_peer_b = rec_peer_a.copy()
            sales_peer_b[:, t_idx:] = 99.0
            oh_peer_b[:, t_idx:] = 0.0
            rec_peer_b[:, t_idx:] = True

            acc_b = ChainSignalAccumulator(dates=dates, sku_ids=sku_ids, config=cfg)
            acc_b.add_store(
                store_format="standard",
                units_sold=sales_b,
                on_hand=oh_b,
                recorded=rec_b,
            )
            acc_b.add_store(
                store_format="standard",
                units_sold=sales_peer_b,
                on_hand=oh_peer_b,
                recorded=rec_peer_b,
            )
            chain_b = acc_b.build()
            res_b = run_store_pipeline(
                store_id="S_CAUSAL",
                dates=dates,
                sku_ids=sku_ids,
                units_sold=sales_b,
                on_hand=oh_b,
                recorded=rec_b,
                on_promo=promo_b,
                store_format="standard",
                chain_signals=chain_b,
                config=cfg,
            )

            day_t_a = [c for c in res_a.candidates if c.candidate_date == target_date]
            day_t_b = [c for c in res_b.candidates if c.candidate_date == target_date]
            assert day_t_a == day_t_b, f"Future leak on seed={seed}, t={target_date}"


def test_incremental_equals_replay_exactly() -> None:
    """Step-by-step incremental updates (with JSON round-trip) equal full replay exactly."""
    cfg = EngineConfig()
    dates, sku_ids, sales, oh, rec, promo = _make_synthetic_panel(seed=42, n_skus=10, n_days=40)
    demand = estimate_store_demand(
        dates=dates,
        sku_ids=sku_ids,
        store_format="standard",
        units_sold=sales,
        on_hand=oh,
        on_promo=promo,
        recorded=rec,
        config=cfg,
    )

    replay = run_filter_replay(
        dates=dates,
        sku_ids=sku_ids,
        units_sold=sales,
        on_hand=oh,
        recorded=rec,
        expected_demand=demand.expected_demand,
        dispersion=demand.dispersion,
        abstain=demand.abstain,
        config=cfg,
    )
    pipeline_full = run_store_pipeline(
        store_id="S_INC",
        dates=dates,
        sku_ids=sku_ids,
        units_sold=sales,
        on_hand=oh,
        recorded=rec,
        on_promo=promo,
        store_format="standard",
        config=cfg,
    )

    # Step-by-step replay with mid-stream JSON round-trips (dict and per-SKU payloads)
    state = init_filter_state(sku_ids, config=cfg)
    inc_candidates = []
    split_day = len(dates) // 2

    for t_idx, cur_date in enumerate(dates):
        if t_idx == split_day:
            # Round-trip store dict serialisation
            state = FilterDayState.from_dict(state.to_dict(), config=cfg)
        elif t_idx == split_day + 5:
            # Round-trip per-SKU filter_state table payload serialisation
            sku_payloads = state.to_sku_payloads(cfg)
            state = FilterDayState.from_sku_payloads(
                sku_ids,
                sku_payloads,
                last_date=state.last_date,
                config=cfg,
            )

        day_cands, next_state = run_store_incremental_step(
            store_id="S_INC",
            state_before_day=state,
            target_date=cur_date,
            units_sold=sales[:, t_idx],
            on_hand=oh[:, t_idx],
            recorded=rec[:, t_idx],
            expected_demand=demand.expected_demand[:, t_idx],
            dispersion=demand.dispersion[:, t_idx],
            abstain=demand.abstain[:, t_idx],
            config=cfg,
        )
        # `pipeline_full` sums expected demand over active silent runs for lost units,
        # while ranks, SKUs, scores, silent_days, expected_daily, and stock match exactly.
        full_day = [c for c in pipeline_full.candidates if c.candidate_date == cur_date]
        assert [
            (c.rank, c.sku_id, c.score, c.silent_days, c.expected_daily, c.last_on_hand)
            for c in day_cands
        ] == [
            (c.rank, c.sku_id, c.score, c.silent_days, c.expected_daily, c.last_on_hand)
            for c in full_day
        ]
        inc_candidates.extend(day_cands)

        # Verify step_filter_day posteriors match replay matrix exactly
        assert np.array_equal(next_state.posteriors(cfg), replay.posterior_phantom[:, t_idx])
        assert np.array_equal(next_state.silent_days, replay.silent_days[:, t_idx])
        state = next_state

    assert len(inc_candidates) == len(pipeline_full.candidates)
    assert np.array_equal(state.log_odds, replay.final_state.log_odds)
    assert np.array_equal(state.silent_days, replay.final_state.silent_days)
    assert state.last_date == replay.final_state.last_date

    # Also test skipping missing dates in incremental step matches daily no-record replay
    gap_state0 = init_filter_state(["SKU_GAP"], config=cfg)
    d0 = date(2026, 2, 1)
    gap_dates = [d0 + timedelta(days=i) for i in range(4)]
    s_rec = run_filter_replay(
        dates=gap_dates,
        sku_ids=["SKU_GAP"],
        units_sold=np.array([[0.0, np.nan, np.nan, 0.0]]),
        on_hand=np.array([[10.0, np.nan, np.nan, 10.0]]),
        recorded=np.array([[True, False, False, True]]),
        expected_demand=np.full((1, 4), 2.0),
        dispersion=np.full((1, 4), 2.0),
        abstain=np.zeros((1, 4), dtype=bool),
        config=cfg,
    )
    step0 = step_filter_day(
        gap_state0,
        current_date=gap_dates[0],
        units_sold=np.array([0.0]),
        on_hand=np.array([10.0]),
        recorded=np.array([True]),
        expected_demand=np.array([2.0]),
        dispersion=np.array([2.0]),
        abstain=np.array([False]),
        config=cfg,
    )
    step3 = step_filter_day(
        step0.state,
        current_date=gap_dates[3],
        units_sold=np.array([0.0]),
        on_hand=np.array([10.0]),
        recorded=np.array([True]),
        expected_demand=np.array([2.0]),
        dispersion=np.array([2.0]),
        abstain=np.array([False]),
        config=cfg,
    )
    assert np.allclose(
        step3.posterior_phantom, s_rec.posterior_phantom[:, 3], atol=1e-12, rtol=1e-12
    )


def test_removing_row_never_raises_score() -> None:
    """Removing a silent row (no record) never raises the suspicion score."""
    cfg = EngineConfig()
    start = date(2026, 3, 1)
    n_days = 25
    dates = [start + timedelta(days=i) for i in range(n_days)]
    sku_ids = ["SKU_REM"]

    sales = np.full((1, n_days), 3.0, dtype=np.float64)
    on_hand = np.full((1, n_days), 12.0, dtype=np.float64)
    recorded = np.ones((1, n_days), dtype=bool)
    # 7-day silent stretch on days 15..21
    sales[0, 15:22] = 0.0

    exp_d = np.full((1, n_days), 3.0, dtype=np.float64)
    disp = np.full((1, n_days), 2.0, dtype=np.float64)
    abstain = np.zeros((1, n_days), dtype=bool)

    base = run_filter_replay(
        dates=dates,
        sku_ids=sku_ids,
        units_sold=sales,
        on_hand=on_hand,
        recorded=recorded,
        expected_demand=exp_d,
        dispersion=disp,
        abstain=abstain,
        config=cfg,
    )

    for drop_day in range(15, 22):
        sales_drop = sales.copy()
        oh_drop = on_hand.copy()
        rec_drop = recorded.copy()
        rec_drop[0, drop_day] = False
        sales_drop[0, drop_day] = np.nan
        oh_drop[0, drop_day] = np.nan

        removed = run_filter_replay(
            dates=dates,
            sku_ids=sku_ids,
            units_sold=sales_drop,
            on_hand=oh_drop,
            recorded=rec_drop,
            expected_demand=exp_d,
            dispersion=disp,
            abstain=abstain,
            config=cfg,
        )
        assert np.all(np.isfinite(removed.posterior_phantom))
        assert np.all(removed.posterior_phantom[0, :] <= base.posterior_phantom[0, :] + 1e-15)
        assert removed.posterior_phantom[0, drop_day] < base.posterior_phantom[0, drop_day]

    # Pipeline check: removing silent day (t-1) never raises morning day-t score
    res_full = run_store_pipeline(
        store_id="S_REM",
        dates=dates,
        sku_ids=sku_ids,
        units_sold=sales,
        on_hand=on_hand,
        recorded=recorded,
        config=cfg,
    )
    sales_m = sales.copy()
    oh_m = on_hand.copy()
    rec_m = recorded.copy()
    rec_m[0, 19] = False
    sales_m[0, 19] = np.nan
    oh_m[0, 19] = np.nan
    res_missing = run_store_pipeline(
        store_id="S_REM",
        dates=dates,
        sku_ids=sku_ids,
        units_sold=sales_m,
        on_hand=oh_m,
        recorded=rec_m,
        config=cfg,
    )
    target_d = dates[20]
    full_scores = [c.score for c in res_full.candidates if c.candidate_date == target_d]
    miss_scores = [c.score for c in res_missing.candidates if c.candidate_date == target_d]
    full_score = full_scores[0] if full_scores else 0.0
    miss_score = miss_scores[0] if miss_scores else 0.0
    assert miss_score <= full_score


def test_zero_on_hand_stock_is_never_phantom_evidence() -> None:
    """Any day with on_hand <= 0 resets suspicion and never appears as phantom evidence."""
    cfg = EngineConfig()
    start = date(2026, 4, 1)
    n_days = 26
    dates = [start + timedelta(days=i) for i in range(n_days)]
    sku_ids = ["SKU_ZERO_STOCK", "SKU_RETURN_AND_OOS"]

    sales = np.full((2, n_days), 4.0, dtype=np.float64)
    on_hand = np.full((2, n_days), 10.0, dtype=np.float64)
    recorded = np.ones((2, n_days), dtype=bool)

    # Days 14..18 silent with positive stock (builds high suspicion)
    sales[:, 14:19] = 0.0
    # Day 19: on_hand == 0 (genuine stock-out -> must reset completely)
    on_hand[0, 19] = 0.0
    # Days 20..25: stay out of stock (on_hand <= 0)
    sales[0, 19:] = 0.0
    on_hand[0, 20:] = 0.0
    on_hand[0, 23] = -1.0

    # SKU 1 has negative sales (customer return) on day 19 and zero stock on day 20
    sales[1, 19] = -2.0
    on_hand[1, 20] = 0.0
    sales[1, 20:] = 0.0
    on_hand[1, 21:] = 0.0

    res = run_store_pipeline(
        store_id="S_OOS",
        dates=dates,
        sku_ids=sku_ids,
        units_sold=sales,
        on_hand=on_hand,
        recorded=recorded,
        config=cfg,
    )

    assert np.all(np.isfinite(res.replay.posterior_phantom))
    # Every day with on_hand <= 0 must reset posterior to prior and silent_days to 0
    for d_idx in range(19, n_days):
        assert res.replay.posterior_phantom[0, d_idx] <= cfg.filter_initial_prior + 1e-12
        assert res.replay.silent_days[0, d_idx] == 0
        assert not res.replay.eligible[0, d_idx]
    for d_idx in range(20, n_days):
        assert res.replay.posterior_phantom[1, d_idx] <= cfg.filter_initial_prior + 1e-12
        assert res.replay.silent_days[1, d_idx] == 0
        assert not res.replay.eligible[1, d_idx]

    # SKU 0 went OOS on day 19 -> absent from morning lists on day >= 20
    late_sku0 = [
        c for c in res.candidates if c.sku_id == "SKU_ZERO_STOCK" and c.candidate_date >= dates[20]
    ]
    assert late_sku0 == []
    # SKU 1 went OOS on day 20 -> absent from morning lists on day >= 21
    late_sku1 = [
        c
        for c in res.candidates
        if c.sku_id == "SKU_RETURN_AND_OOS" and c.candidate_date >= dates[21]
    ]
    assert late_sku1 == []
