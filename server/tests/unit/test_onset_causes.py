"""Unit tests for Prompt 7B causal onset interval and cause hypothesis rules."""

from __future__ import annotations

import csv
from datetime import date, timedelta
from pathlib import Path

import numpy as np
from app.domain.models import SourceKind
from app.domain.scope import Role, Scope
from app.repositories.sqlite import SQLAlchemyStoreRepository, create_session_factory
from cli.detect_basic import run_detect_basic
from engine.causes import evaluate_cause_hypotheses
from engine.config import EngineConfig
from engine.demand import estimate_store_demand
from engine.features import build_store_feature_context
from engine.filter import init_filter_state, step_filter_day
from engine.onset import estimate_onset_interval
from engine.pipeline import run_store_pipeline


def _make_dates(start: date, n: int) -> list[date]:
    return [start + timedelta(days=i) for i in range(n)]


def test_cause_rules_classify_each_cause_and_respect_missing_fields() -> None:
    """Each of the 4 cause rules wins its designed case and disables missing feeds."""
    n_days = 45
    dates = _make_dates(date(2026, 5, 1), n_days)
    skus = ["SKU-RECV", "SKU-TRANS", "SKU-SIB1", "SKU-SIB2", "SKU-FROZ", "SKU-UNEXP"]
    cats = ["Dairy", "Snacks", "Snacks", "Snacks", "Beverages", "Care"]
    n_skus = len(skus)
    rng = np.random.default_rng(702)

    units = np.zeros((n_skus, n_days), dtype=np.float64)
    oh = np.full((n_skus, n_days), 10.0, dtype=np.float64)
    rec = np.ones((n_skus, n_days), dtype=bool)
    promo = np.zeros((n_skus, n_days), dtype=bool)

    onset_idx = 34
    for k in range(n_skus):
        units[k, :onset_idx] = rng.poisson(2.0, size=onset_idx).astype(np.float64)
        oh[k, :onset_idx] = 12.0
    # Slight non-flat movement on SKU-UNEXP up to day 42 so frozen_days < cause_frozen_min_days
    oh[5, onset_idx : onset_idx + 8] = np.array([12.0, 11.0, 10.0, 9.0, 8.0, 8.0, 7.0, 7.0])

    # 1. receiving_or_putaway: booked stock jump near onset with 0 sales afterwards
    oh[0, onset_idx - 1 :] = 24.0
    units[0, onset_idx - 1 :] = 0.0

    # 2. transposition_or_misshelf: sibling Snacks SKUs surge strongly at onset
    units[1, onset_idx:] = 0.0
    units[2, onset_idx:] = 6.0
    units[3, onset_idx:] = 7.0

    # 3. record_frozen: strictly flat positive stock >= 4 days, no jump, no sibling surge
    units[4, onset_idx:] = 0.0
    oh[4, onset_idx:] = 10.0

    # 4. unexplained_loss_or_damage: silent run, recent stock changes (not frozen), no jump/uplift
    units[5, onset_idx:] = 0.0

    cfg = EngineConfig(official_slot_fill=False, systemic_router_enabled=False)
    eval_day = 42  # 8 silent days after onset

    # Direct cause evaluation on each planted scenario
    feat_ctx = build_store_feature_context(
        dates=dates,
        sku_ids=skus,
        units_sold=units,
        on_hand=oh,
        recorded=rec,
        on_promo=promo,
        sku_categories=cats,
        config=cfg,
        log_disabled=False,
    )

    res_recv = evaluate_cause_hypotheses(
        day_idx=eval_day,
        sku_idx=0,
        onset_idx=onset_idx,
        silent_days=8,
        expected_lost_units=16.0,
        last_on_hand=24.0,
        units_sold_row=units[0],
        on_hand_row=oh[0],
        recorded_row=rec[0],
        feature_context=feat_ctx,
        config=cfg,
    )
    assert res_recv.hypotheses[0].cause == "receiving_or_putaway"
    assert res_recv.hypotheses[0].is_hypothesis is True
    assert "Hypothesis:" in res_recv.hypotheses[0].label
    assert res_recv.hypotheses[0].evidence["stock_increase_units"] == 12.0

    # Deliveries hidden -> receiving_or_putaway disabled and NEVER fires
    res_recv_hidden = evaluate_cause_hypotheses(
        day_idx=eval_day,
        sku_idx=0,
        onset_idx=onset_idx,
        silent_days=8,
        expected_lost_units=16.0,
        last_on_hand=24.0,
        units_sold_row=units[0],
        on_hand_row=oh[0],
        recorded_row=rec[0],
        feature_context=feat_ctx,
        deliveries_visible=False,
        config=cfg,
    )
    assert "receiving_or_putaway" in res_recv_hidden.disabled_causes
    assert all(h.cause != "receiving_or_putaway" for h in res_recv_hidden.hypotheses)

    res_recv_no_oh = evaluate_cause_hypotheses(
        day_idx=eval_day,
        sku_idx=0,
        onset_idx=onset_idx,
        silent_days=8,
        expected_lost_units=16.0,
        last_on_hand=24.0,
        units_sold_row=units[0],
        on_hand_row=None,
        recorded_row=rec[0],
        feature_context=feat_ctx,
        config=cfg,
    )
    assert "receiving_or_putaway" in res_recv_no_oh.disabled_causes
    assert all(h.cause != "receiving_or_putaway" for h in res_recv_no_oh.hypotheses)

    # transposition_or_misshelf wins when category siblings surge
    res_trans = evaluate_cause_hypotheses(
        day_idx=eval_day,
        sku_idx=1,
        onset_idx=onset_idx,
        silent_days=8,
        expected_lost_units=16.0,
        last_on_hand=12.0,
        units_sold_row=units[1],
        on_hand_row=oh[1],
        recorded_row=rec[1],
        feature_context=feat_ctx,
        config=cfg,
    )
    assert res_trans.hypotheses[0].cause == "transposition_or_misshelf"
    assert res_trans.hypotheses[0].evidence["sibling_uplift_at_onset"] > 0.15

    # Missing category -> transposition_or_misshelf disabled
    feat_no_cat = build_store_feature_context(
        dates=dates,
        sku_ids=skus,
        units_sold=units,
        on_hand=oh,
        recorded=rec,
        on_promo=promo,
        sku_categories=None,
        config=cfg,
        log_disabled=False,
    )
    res_trans_nocat = evaluate_cause_hypotheses(
        day_idx=eval_day,
        sku_idx=1,
        onset_idx=onset_idx,
        silent_days=8,
        expected_lost_units=16.0,
        last_on_hand=12.0,
        units_sold_row=units[1],
        on_hand_row=oh[1],
        recorded_row=rec[1],
        feature_context=feat_no_cat,
        config=cfg,
    )
    assert "transposition_or_misshelf" in res_trans_nocat.disabled_causes
    assert all(h.cause != "transposition_or_misshelf" for h in res_trans_nocat.hypotheses)

    # record_frozen wins when stock flat >= 4d with no jump and no sibling uplift
    res_frozen = evaluate_cause_hypotheses(
        day_idx=eval_day,
        sku_idx=4,
        onset_idx=onset_idx,
        silent_days=8,
        expected_lost_units=16.0,
        last_on_hand=10.0,
        units_sold_row=units[4],
        on_hand_row=oh[4],
        recorded_row=rec[4],
        feature_context=feat_ctx,
        config=cfg,
    )
    assert res_frozen.hypotheses[0].cause == "record_frozen"

    # unexplained_loss_or_damage wins when no jump, no sibling surge, and stock not frozen
    res_unexp = evaluate_cause_hypotheses(
        day_idx=eval_day,
        sku_idx=5,
        onset_idx=onset_idx,
        silent_days=8,
        expected_lost_units=16.0,
        last_on_hand=7.0,
        units_sold_row=units[5],
        on_hand_row=oh[5],
        recorded_row=rec[5],
        feature_context=feat_ctx,
        evidence_values={"frozen_days": 2},
        config=cfg,
    )
    assert res_unexp.hypotheses[0].cause == "unexplained_loss_or_damage"


def test_synthetic_planted_onset_interval_contains_true_onset_and_never_alters_ranking() -> None:
    """Synthetic-only planted phantom episodes: onset interval catches truth & preserves ranks."""
    n_days = 65
    dates = _make_dates(date(2026, 4, 1), n_days)
    n_episodes = 18
    n_healthy = 15
    n_total = n_episodes + n_healthy
    skus = [f"SKU-{i:02d}" for i in range(n_episodes)] + [
        f"SKU-OK-{j:02d}" for j in range(n_healthy)
    ]
    cats = ["Grocery" if i % 2 == 0 else "Beverages" for i in range(n_total)]
    rng = np.random.default_rng(7021)

    units = np.zeros((n_total, n_days), dtype=np.float64)
    oh = np.full((n_total, n_days), 14.0, dtype=np.float64)
    rec = np.ones((n_total, n_days), dtype=bool)
    promo = np.zeros((n_total, n_days), dtype=bool)

    planted_onsets: dict[str, int] = {}
    eval_indices: dict[str, int] = {}
    rates = [1.2, 1.8, 2.5, 3.2, 0.9, 1.5]
    for i in range(n_episodes):
        kid = skus[i]
        rate = rates[i % len(rates)]
        onset_idx = 38 + (i % 10)
        planted_onsets[kid] = onset_idx
        eval_indices[kid] = min(n_days - 1, onset_idx + 5)
        units[i, :onset_idx] = rng.poisson(rate, size=onset_idx).astype(np.float64)
        # Ensure positive stock on and after onset, zero sales from onset onward
        units[i, onset_idx:] = 0.0
        oh[i, onset_idx - 1 :] = 12.0
    for j in range(n_episodes, n_total):
        units[j, :] = np.maximum(1.0, rng.poisson(2.5, size=n_days).astype(np.float64))

    cfg = EngineConfig(official_slot_fill=False, systemic_router_enabled=False)
    demand_est = estimate_store_demand(
        dates=dates,
        sku_ids=skus,
        store_format="Market",
        units_sold=units,
        on_hand=oh,
        on_promo=promo,
        recorded=rec,
        config=cfg,
    )
    state = init_filter_state(skus, config=cfg)
    post_hist = np.zeros((n_total, n_days), dtype=np.float64)
    silent_hist = np.zeros((n_total, n_days), dtype=np.int64)
    for d_idx, d_val in enumerate(dates):
        step = step_filter_day(
            state,
            current_date=d_val,
            units_sold=units[:, d_idx],
            on_hand=oh[:, d_idx],
            recorded=rec[:, d_idx],
            expected_demand=demand_est.expected_demand[:, d_idx],
            dispersion=demand_est.dispersion[:, d_idx],
            abstain=demand_est.abstain[:, d_idx],
            config=cfg,
        )
        state = step.state
        post_hist[:, d_idx] = step.posterior_phantom
        silent_hist[:, d_idx] = step.silent_days

    hits = 0
    for i in range(n_episodes):
        kid = skus[i]
        ev_idx = eval_indices[kid]
        est = estimate_onset_interval(
            dates=dates,
            day_idx=ev_idx,
            post_hist_row=post_hist[i],
            silent_hist_row=silent_hist[i],
            units_sold_row=units[i],
            recorded_row=rec[i],
            expected_demand_row=demand_est.expected_demand[i],
            config=cfg,
        )
        assert est.onset_earliest is not None
        assert est.onset_most_likely is not None
        assert est.onset_latest is not None
        assert est.onset_earliest <= est.onset_most_likely <= est.onset_latest
        assert est.expected_lost_since_onset > 0.0
        planted_date = dates[planted_onsets[kid]]
        if est.onset_earliest <= planted_date <= est.onset_latest:
            hits += 1

    hit_rate = hits / n_episodes
    print(f"Synthetic-only onset interval containment rate: {hits}/{n_episodes} ({hit_rate:.1%})")
    assert hit_rate >= 0.80

    # End-to-end pipeline check: onset/causes populated & never alter ranking
    res_vis = run_store_pipeline(
        store_id="STR-SYN-01",
        dates=dates,
        sku_ids=skus,
        units_sold=units,
        on_hand=oh,
        recorded=rec,
        on_promo=promo,
        sku_categories=cats,
        config=cfg,
        log_disabled_features=False,
        deliveries_visible=True,
    )
    res_hidden = run_store_pipeline(
        store_id="STR-SYN-01",
        dates=dates,
        sku_ids=skus,
        units_sold=units,
        on_hand=oh,
        recorded=rec,
        on_promo=promo,
        sku_categories=None,
        config=cfg,
        log_disabled_features=False,
        deliveries_visible=False,
    )
    assert res_vis.candidates
    assert [
        (c.candidate_date, c.store_id, c.sku_id, c.rank, c.score) for c in res_vis.candidates
    ] == [(c.candidate_date, c.store_id, c.sku_id, c.rank, c.score) for c in res_hidden.candidates]
    sample_c = res_vis.candidates[-1]
    assert sample_c.onset_earliest is not None
    assert sample_c.onset_most_likely is not None
    assert len(sample_c.cause_hypotheses) >= 1
    assert all(h["is_hypothesis"] is True for h in sample_c.cause_hypotheses)
    assert all(
        all(h["cause"] != "receiving_or_putaway" for h in c.cause_hypotheses)
        for c in res_hidden.candidates
    )


def test_onset_and_hypotheses_persist_to_candidates_table(tmp_path: Path) -> None:
    """`run_detect_basic` persists onset dates and cause hypotheses to `candidates` table."""
    dates = _make_dates(date(2026, 6, 1), 35)
    skus = ["SKU-A", "SKU-B"]
    rng = np.random.default_rng(11)
    units = np.zeros((2, 35), dtype=np.float64)
    oh = np.full((2, 35), 10.0, dtype=np.float64)
    units[0, :28] = rng.poisson(2.5, size=28).astype(np.float64)
    units[1, :] = rng.poisson(1.5, size=35).astype(np.float64)
    oh[0, 27:] = 22.0

    samples_dir = tmp_path / "samples"
    samples_dir.mkdir()
    with (samples_dir / "stores_sample.csv").open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["store_id", "name", "store_format", "region", "timezone"])
        w.writerow(["STR-DB-1", "Store 1", "Market", "South", "Asia/Kolkata"])
    with (samples_dir / "skus_sample.csv").open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["sku_id", "name", "category", "unit_price", "unit_margin"])
        for kid in skus:
            w.writerow([kid, kid, "Dairy", "60", "15"])
    with (samples_dir / "observations_sample.csv").open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["date", "store_id", "sku_id", "units_sold", "on_hand", "on_promo"])
        for d_i, d_val in enumerate(dates):
            for k_i, kid in enumerate(skus):
                w.writerow(
                    [d_val.isoformat(), "STR-DB-1", kid, int(units[k_i, d_i]), int(oh[k_i, d_i]), 0]
                )

    db_url = f"sqlite:///{(tmp_path / 'onset_persist.db').as_posix()}"
    cfg = EngineConfig(official_slot_fill=False, systemic_router_enabled=False)
    source_kind, db_cands = run_detect_basic(
        database_url=db_url,
        parquet_dir=tmp_path / "pq",
        samples_dir=samples_dir,
        use_sample=True,
        config=cfg,
    )
    assert source_kind == SourceKind.SYNTHETIC
    assert db_cands

    sf = create_session_factory(db_url)
    repo = SQLAlchemyStoreRepository(sf)
    stored = repo.list_candidates(
        Scope(user_id="admin", role=Role.ADMIN, allowed_store_ids=frozenset({"STR-DB-1"})),
        candidate_date=dates[-1],
    )
    assert len(stored) == 1
    assert stored[0].sku_id == "SKU-A"
    assert stored[0].onset_earliest is not None
    assert stored[0].onset_most_likely is not None
    assert stored[0].onset_earliest <= stored[0].onset_most_likely <= dates[-1]
    assert len(stored[0].cause_hypotheses) >= 1
    assert stored[0].cause_hypotheses[0]["cause"] == "receiving_or_putaway"
    assert all(h["is_hypothesis"] is True for h in stored[0].cause_hypotheses)
