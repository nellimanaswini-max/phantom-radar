"""Tests for Prompt 9B learned re-ranker: parity, leakage, as-of, shuffle, determinism."""

from __future__ import annotations

import csv
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pytest
from cli.submit import run_submit
from cli.train import load_learned_static_metadata, run_train
from engine.config import EngineConfig
from engine.demand import ChainSignalAccumulator, estimate_store_demand
from engine.features import build_store_feature_context
from engine.filter import init_filter_state, step_filter_day
from engine.learned import (
    FEATURE_NAMES,
    DayCandidateBatch,
    LearnedModelBundle,
    build_day_candidate_features,
    precompute_store_learned_context,
)


def _make_mini_learned_dataset(
    base_dir: Path,
    *,
    n_days: int = 80,
    include_hidden_truth: bool = False,
) -> tuple[Path, list[date]]:
    """Build deterministic multi-store CSV/master fixture for Prompt 9B tests."""
    base_dir.mkdir(parents=True, exist_ok=True)
    start = date(2026, 5, 1)
    dates = [start + timedelta(days=i) for i in range(n_days)]
    stores = [
        ("STR-D1", "Hyper", "South", "dev_labelled"),
        ("STR-D2", "Market", "West", "dev_labelled"),
        ("STR-D3", "Express", "North", "dev_labelled"),
        ("STR-D4", "Hyper", "East", "dev_labelled"),
        ("STR-D5", "Market", "Central", "dev_labelled"),
        ("STR-H1", "Hyper", "South", "test_hidden"),
    ]
    skus = [f"SKU-{i:03d}" for i in range(30)]

    with (base_dir / "stores_sample.csv").open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(
            ["store_id", "name", "store_format", "region", "size_sqft", "city_tier", "label_split"]
        )
        for sid, fmt, reg, sp in stores:
            w.writerow([sid, sid, fmt, reg, 12000, 1, sp])

    with (base_dir / "skus_sample.csv").open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(
            [
                "sku_id",
                "name",
                "category",
                "sub_category",
                "unit_price",
                "unit_margin",
                "shelf_life_class",
                "case_pack",
            ]
        )
        for idx, kid in enumerate(skus):
            w.writerow(
                [
                    kid,
                    kid,
                    "Dairy" if idx % 2 == 0 else "Snacks",
                    "Milk" if idx % 2 == 0 else "Chips",
                    100.0 + idx,
                    25.0 + idx * 0.5,
                    "short" if idx % 2 == 0 else "long",
                    6,
                ]
            )

    with (base_dir / "holiday_calendar.csv").open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["date", "holiday_name", "holiday_type", "scope", "date_certainty"])
        w.writerow(["2026-06-15", "Festival One", "festival", "national", "lunar"])
        w.writerow(["2026-07-04", "Fixed Day", "national_holiday", "national", "fixed"])

    rng = np.random.default_rng(12345)
    obs_rows: list[list[object]] = []
    truth_rows: list[list[object]] = []

    for s_idx, (sid, _fmt, _reg, sp) in enumerate(stores):
        for d_idx, d in enumerate(dates):
            for k_idx, kid in enumerate(skus):
                allow_ep = sp == "dev_labelled" or include_hidden_truth
                is_phantom = allow_ep and (
                    (k_idx in (0, 1, 2) and 25 <= d_idx < 56)
                    or (k_idx in (4, 5, 6, 7) and 50 <= d_idx < 78)
                )
                is_misplaced = allow_ep and (k_idx in (8, 9) and 38 <= d_idx < 72)
                is_delisted = allow_ep and (k_idx == 3 and 30 <= d_idx < 76)

                if is_phantom or is_misplaced or is_delisted:
                    sold = 0
                    oh = 14
                else:
                    sold = int(rng.poisson(3.0))
                    oh = int(rng.integers(5, 30))
                promo = 1 if (d_idx % 10 == 0 and k_idx % 3 == 0) else 0
                obs_rows.append([d.isoformat(), sid, kid, sold, oh, promo])

                if d_idx >= 30 and (sp == "dev_labelled" or include_hidden_truth):
                    if is_phantom:
                        truth_rows.append(
                            [d.isoformat(), sid, kid, "phantom", f"EP-{s_idx}-P{k_idx}"]
                        )
                    elif is_misplaced:
                        truth_rows.append(
                            [d.isoformat(), sid, kid, "misplaced", f"EP-{s_idx}-M{k_idx}"]
                        )
                    elif is_delisted:
                        truth_rows.append(
                            [d.isoformat(), sid, kid, "delisted", f"EP-{s_idx}-D{k_idx}"]
                        )

    with (base_dir / "observations_sample.csv").open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["date", "store_id", "sku_id", "units_sold", "on_hand", "on_promo"])
        w.writerows(obs_rows)

    with (base_dir / "truth_sample.csv").open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["date", "store_id", "sku_id", "label_type", "episode_id"])
        w.writerows(truth_rows)

    return base_dir, dates


def test_shared_feature_builder_causality_and_no_id_leakage(tmp_path: Path) -> None:
    """Features exclude IDs/label_split, match between train & inference, and block >= D leakage."""
    for forbidden in ("store_id", "sku_id", "label_split"):
        assert forbidden not in FEATURE_NAMES

    data_dir, dates = _make_mini_learned_dataset(tmp_path / "data")
    cfg = EngineConfig(
        official_slot_fill=True,
        use_target_day_promo=False,
        ranker="learned",
        learned_candidate_pool_size=25,
    )
    sku_meta, store_meta, _splits, _cv, _sv, holidays = load_learned_static_metadata(
        data_dir, use_sample=True
    )

    n_skus = 30
    n_days = len(dates)
    rng = np.random.default_rng(77)
    sales_a = rng.poisson(3.0, size=(n_skus, n_days)).astype(np.float64)
    oh_a = rng.integers(5, 25, size=(n_skus, n_days)).astype(np.float64)
    promo_a = rng.random((n_skus, n_days)) < 0.1
    rec_a = np.ones((n_skus, n_days), dtype=bool)
    sales_a[0, 35:45] = 0.0
    oh_a[0, 35:45] = 10.0

    target_idx = 42
    target_d = dates[target_idx]

    # Perturb ALL observations, stock, and promo on or after target_d (>= target_idx)
    sales_b = sales_a.copy()
    oh_b = oh_a.copy()
    promo_b = promo_a.copy()
    rec_b = rec_a.copy()
    sales_b[:, target_idx:] = 99.0
    oh_b[:, target_idx:] = 0.0
    promo_b[:, target_idx:] = ~promo_b[:, target_idx:]

    def _compute_batch_and_pipeline(
        s: np.ndarray, oh: np.ndarray, pr: np.ndarray, rc: np.ndarray
    ) -> DayCandidateBatch:
        acc = ChainSignalAccumulator(
            dates=dates, sku_ids=[f"SKU-{i:03d}" for i in range(n_skus)], config=cfg
        )
        acc.add_store(store_format="Hyper", units_sold=s, on_hand=oh, recorded=rc)
        cs = acc.build()
        skus = [f"SKU-{i:03d}" for i in range(n_skus)]
        dem = estimate_store_demand(
            dates=dates,
            sku_ids=skus,
            store_format="Hyper",
            units_sold=s,
            on_hand=oh,
            on_promo=pr,
            recorded=rc,
            chain_signals=cs,
            config=cfg,
        )
        fctx = build_store_feature_context(
            dates=dates,
            sku_ids=skus,
            units_sold=s,
            on_hand=oh,
            recorded=rc,
            on_promo=pr,
            chain_signals=cs,
            config=cfg,
            log_disabled=False,
        )
        lctx = precompute_store_learned_context(
            dates=dates,
            sku_ids=skus,
            units_sold=s,
            on_hand=oh,
            recorded=rc,
            on_promo=pr,
            sku_meta_map=sku_meta,
            store_meta=store_meta.get("STR-D1"),
            config=cfg,
        )
        st = init_filter_state(skus, config=cfg)
        for i in range(target_idx):
            st = step_filter_day(
                st,
                current_date=dates[i],
                units_sold=s[:, i],
                on_hand=oh[:, i],
                recorded=rc[:, i],
                expected_demand=dem.expected_demand[:, i],
                dispersion=dem.dispersion[:, i],
                abstain=dem.abstain[:, i],
                config=cfg,
            ).state
        batch = build_day_candidate_features(
            store_id="STR-D1",
            target_date=target_d,
            day_idx=target_idx,
            state_before_day=st,
            demand_estimate=dem,
            feature_context=fctx,
            learned_context=lctx,
            holidays=holidays,
            on_promo_target_day=pr[:, target_idx],
            config=cfg,
        )
        return batch

    batch_a = _compute_batch_and_pipeline(sales_a, oh_a, promo_a, rec_a)
    batch_b = _compute_batch_and_pipeline(sales_b, oh_b, promo_b, rec_b)

    assert batch_a.sku_ids == batch_b.sku_ids
    assert np.array_equal(batch_a.features, batch_b.features)

    # Verify target_day promo is strictly excluded (0.0) when use_target_day_promo=False
    promo_col_idx = FEATURE_NAMES.index("promo_target_day")
    assert np.all(batch_a.features[:, promo_col_idx] == 0.0)


def test_hidden_test_store_rejection_determinism_shuffle_and_as_of_parity(tmp_path: Path) -> None:
    """Reject hidden test stores in training, test determinism, shuffle sanity, and as-of parity."""
    # 1. Hidden test store leakage guard
    bad_dir, _dates = _make_mini_learned_dataset(tmp_path / "bad_data", include_hidden_truth=True)
    cfg = EngineConfig(
        ranker="learned",
        learned_candidate_pool_size=25,
        learned_min_child_samples=5,
        learned_n_estimators=40,
        backtest_bootstrap_reps=20,
    )
    with pytest.raises(ValueError, match="Hidden test stores"):
        run_train(
            data_dir=bad_dir,
            use_sample=True,
            model_out_path=tmp_path / "m_bad.json",
            report_out_dir=tmp_path / "rep_bad",
            write_docs=False,
            config=cfg,
        )

    # 2. Clean training determinism (two runs -> exact identical model JSON & predictions)
    clean_dir, dates = _make_mini_learned_dataset(
        tmp_path / "clean_data", include_hidden_truth=False
    )
    m1, rep1 = run_train(
        data_dir=clean_dir,
        use_sample=True,
        model_out_path=tmp_path / "m1.json",
        report_out_dir=tmp_path / "rep1",
        write_docs=False,
        config=cfg,
    )
    m2, rep2 = run_train(
        data_dir=clean_dir,
        use_sample=True,
        model_out_path=tmp_path / "m2.json",
        report_out_dir=tmp_path / "rep2",
        write_docs=False,
        config=cfg,
    )
    assert m1.read_text(encoding="utf-8") != ""
    b1 = LearnedModelBundle.from_json_str(m1.read_text(encoding="utf-8"))
    b2 = LearnedModelBundle.from_json_str(m2.read_text(encoding="utf-8"))
    assert b1.ranker_model_str == b2.ranker_model_str
    assert b1.type_model_str == b2.type_model_str
    assert b1.calibrator == b2.calibrator
    assert rep1["learned_heldout"]["precision_at_20"] == rep2["learned_heldout"]["precision_at_20"]

    # 3. Label-shuffle sanity check: shuffled labels drop held-out precision
    _ms, rep_shuf = run_train(
        data_dir=clean_dir,
        use_sample=True,
        model_out_path=tmp_path / "m_shuf.json",
        report_out_dir=tmp_path / "rep_shuf",
        write_docs=False,
        shuffle_labels_seed=99,
        config=cfg,
    )
    assert (
        rep_shuf["learned_heldout"]["precision_at_20"] <= rep1["learned_heldout"]["precision_at_20"]
    )

    # 4. As-of equality + <= 20 budget via clean-clone run_submit with ranker='learned'
    as_of = dates[65]
    sub_trunc = tmp_path / "sub_trunc.csv"
    run_submit(
        data_dir=clean_dir,
        samples_dir=clean_dir,
        test_output_path=sub_trunc,
        use_sample=True,
        as_of_date=as_of,
        run_official_eval=False,
        config=cfg,
    )
    rows_trunc = list(csv.DictReader(sub_trunc.open(encoding="utf-8")))
    assert rows_trunc
    by_sd: dict[tuple[str, str], int] = {}
    for r in rows_trunc:
        key = (r["date"], r["store_id"])
        by_sd[key] = by_sd.get(key, 0) + 1
    assert max(by_sd.values()) <= 20

    # Run clean-clone submit against a physically truncated dataset
    # (observations <= as_of, labels <= as_of - 1)
    trunc_dir = tmp_path / "phys_trunc"
    trunc_dir.mkdir(parents=True, exist_ok=True)
    for fname in ("stores_sample.csv", "skus_sample.csv", "holiday_calendar.csv"):
        (trunc_dir / fname).write_text(
            (clean_dir / fname).read_text(encoding="utf-8"), encoding="utf-8"
        )
    with (
        (clean_dir / "truth_sample.csv").open("r", encoding="utf-8", newline="") as fin,
        (trunc_dir / "truth_sample.csv").open("w", encoding="utf-8", newline="") as fout,
    ):
        rdr = csv.DictReader(fin)
        assert rdr.fieldnames is not None
        wtr = csv.DictWriter(fout, fieldnames=rdr.fieldnames)
        wtr.writeheader()
        for r in rdr:
            if r["date"] <= (as_of - timedelta(days=1)).isoformat():
                wtr.writerow(r)
    with (
        (clean_dir / "observations_sample.csv").open("r", encoding="utf-8", newline="") as fin,
        (trunc_dir / "observations_sample.csv").open("w", encoding="utf-8", newline="") as fout,
    ):
        rdr = csv.DictReader(fin)
        assert rdr.fieldnames is not None
        wtr = csv.DictWriter(fout, fieldnames=rdr.fieldnames)
        wtr.writeheader()
        for r in rdr:
            if r["date"] <= as_of.isoformat():
                wtr.writerow(r)

    sub_phys = tmp_path / "sub_phys.csv"
    run_submit(
        data_dir=trunc_dir,
        samples_dir=trunc_dir,
        test_output_path=sub_phys,
        use_sample=True,
        run_official_eval=False,
        model_path=tmp_path / "phys_model.json",
        config=cfg,
    )
    rows_phys = list(csv.DictReader(sub_phys.open(encoding="utf-8")))
    # Compare for dates <= as_of (when D-1 <= as_of - 1, model trained identically on <= as_of - 1)
    t_map = {
        (r["date"], r["store_id"], r["rank"]): (r["sku_id"], r["confidence"])
        for r in rows_trunc
        if r["date"] <= as_of.isoformat()
    }
    p_map = {
        (r["date"], r["store_id"], r["rank"]): (r["sku_id"], r["confidence"])
        for r in rows_phys
        if r["date"] <= as_of.isoformat()
    }
    assert t_map == p_map
