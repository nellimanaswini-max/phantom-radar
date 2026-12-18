"""Property & repository tests for Prompt 7C detectability and blind spots (Pillar P3)."""

from __future__ import annotations

import csv
from datetime import date, timedelta
from pathlib import Path

import numpy as np
from app.domain.models import SourceKind
from app.domain.scope import Role, Scope
from app.repositories.sqlite import SQLAlchemyStoreRepository, create_session_factory
from cli.detect_basic import run_detect_basic
from engine.config import EngineConfig
from engine.demand import estimate_store_demand
from engine.detectability import (
    assess_sku_store_detectability,
    assess_store_detectability,
    compute_days_to_detect,
    summarize_detectability_coverage,
)
from hypothesis import given, settings
from hypothesis import strategies as st


@settings(max_examples=80, deadline=None)
@given(
    mu_low=st.floats(min_value=0.0, max_value=15.0, allow_nan=False, allow_infinity=False),
    delta=st.floats(min_value=0.0, max_value=20.0, allow_nan=False, allow_infinity=False),
    dispersion=st.floats(min_value=0.25, max_value=25.0, allow_nan=False, allow_infinity=False),
)
def test_higher_expected_demand_never_increases_days_to_detect(
    mu_low: float,
    delta: float,
    dispersion: float,
) -> None:
    """Property: raising expected daily demand never increases days-to-detect."""
    cfg = EngineConfig()
    mu_high = mu_low + delta
    d_lo = compute_days_to_detect(
        expected_daily_demand=mu_low,
        dispersion=dispersion,
        abstain=False,
        config=cfg,
    )
    d_hi = compute_days_to_detect(
        expected_daily_demand=mu_high,
        dispersion=dispersion,
        abstain=False,
        config=cfg,
    )
    if d_lo is not None:
        assert d_hi is not None
        assert d_hi <= d_lo

    a_lo = assess_sku_store_detectability(
        store_id="STR-1",
        sku_id="SKU-1",
        expected_daily_demand=mu_low,
        dispersion=dispersion,
        abstain=False,
        config=cfg,
    )
    a_hi = assess_sku_store_detectability(
        store_id="STR-1",
        sku_id="SKU-1",
        expected_daily_demand=mu_high,
        dispersion=dispersion,
        abstain=False,
        config=cfg,
    )
    if not a_lo.is_blind_spot:
        assert not a_hi.is_blind_spot
    assert a_hi.cycle_count_cadence_days >= a_lo.cycle_count_cadence_days


@settings(max_examples=30, deadline=None)
@given(
    expected_rate=st.floats(min_value=0.0, max_value=25.0, allow_nan=False, allow_infinity=False),
    dispersion=st.floats(min_value=0.25, max_value=25.0, allow_nan=False, allow_infinity=False),
)
def test_brand_new_sku_abstain_is_always_blind_spot(
    expected_rate: float,
    dispersion: float,
) -> None:
    """Property: any abstained / brand-new SKU is flagged as a blind spot with fastest cadence."""
    cfg = EngineConfig()
    assessment = assess_sku_store_detectability(
        store_id="STR-1",
        sku_id="SKU-NEW",
        expected_daily_demand=expected_rate,
        dispersion=dispersion,
        abstain=True,
        config=cfg,
    )
    assert assessment.days_to_detect is None
    assert assessment.is_blind_spot is True
    assert assessment.cycle_count_cadence_days == cfg.detectability_blind_spot_cadence_days


def test_brand_new_sku_from_demand_pipeline_and_sqlite_persistence(tmp_path: Path) -> None:
    """Brand-new SKU abstains -> blind spot; 14-day coverage & DB persistence match contract."""
    n_days = 40
    start = date(2026, 6, 1)
    dates = [start + timedelta(days=i) for i in range(n_days)]
    skus = ["SKU-FAST", "SKU-SLOW", "SKU-NEW"]
    rng = np.random.default_rng(703)

    units = np.zeros((3, n_days), dtype=np.float64)
    oh = np.full((3, n_days), 15.0, dtype=np.float64)
    rec = np.ones((3, n_days), dtype=bool)
    promo = np.zeros((3, n_days), dtype=bool)

    units[0, :] = rng.poisson(3.0, size=n_days).astype(np.float64)
    units[1, :] = (rng.random(n_days) < 0.08).astype(np.float64)
    # Brand-new SKU recorded only for last 2 days (< min_history_days=7)
    rec[2, : n_days - 2] = False
    units[2, : n_days - 2] = np.nan
    oh[2, : n_days - 2] = np.nan
    units[2, n_days - 2 :] = 1.0
    oh[2, n_days - 2 :] = 10.0

    cfg = EngineConfig()
    dem = estimate_store_demand(
        dates=dates,
        sku_ids=skus,
        store_format="Market",
        units_sold=units,
        on_hand=oh,
        on_promo=promo,
        recorded=rec,
        config=cfg,
    )
    assert bool(dem.abstain[2, -1]) is True

    assessed = assess_store_detectability(
        store_id="STR-01",
        sku_ids=skus,
        expected_daily_demand=dem.expected_demand[:, -1],
        dispersion=dem.dispersion[:, -1],
        abstain=dem.abstain[:, -1],
        config=cfg,
    )
    by_sku = {a.sku_id: a for a in assessed}
    assert by_sku["SKU-FAST"].is_blind_spot is False
    assert by_sku["SKU-FAST"].days_to_detect is not None
    assert by_sku["SKU-FAST"].days_to_detect <= cfg.detectability_window_days
    assert by_sku["SKU-NEW"].is_blind_spot is True
    assert by_sku["SKU-NEW"].days_to_detect is None
    assert by_sku["SKU-NEW"].cycle_count_cadence_days == cfg.detectability_blind_spot_cadence_days

    cov = summarize_detectability_coverage(assessed, config=cfg)
    assert cov.total_pairs == 3
    assert 0.0 <= cov.coverage_share <= 1.0
    assert cov.window_days == 14
    assert "not an empirical detection claim" in cov.statement

    # Also verify full SQLite persistence through detect_basic + scoped reads
    samples_dir = tmp_path / "samples"
    samples_dir.mkdir()
    with (samples_dir / "stores_sample.csv").open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["store_id", "name", "store_format", "region", "timezone"])
        w.writerow(["STR-01", "Store 1", "Market", "South", "Asia/Kolkata"])
        w.writerow(["STR-02", "Store 2", "Market", "North", "Asia/Kolkata"])
    with (samples_dir / "skus_sample.csv").open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["sku_id", "name", "category", "unit_price", "unit_margin"])
        for kid in skus:
            w.writerow([kid, kid, "Dairy", "80", "20"])
    with (samples_dir / "observations_sample.csv").open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["date", "store_id", "sku_id", "units_sold", "on_hand", "on_promo"])
        for sid in ("STR-01", "STR-02"):
            for d_i, d_val in enumerate(dates):
                for k_i, kid in enumerate(skus):
                    if rec[k_i, d_i]:
                        w.writerow(
                            [
                                d_val.isoformat(),
                                sid,
                                kid,
                                int(units[k_i, d_i]),
                                int(oh[k_i, d_i]),
                                0,
                            ]
                        )

    db_url = f"sqlite:///{(tmp_path / 'det.db').as_posix()}"
    src_kind, _cands = run_detect_basic(
        database_url=db_url,
        parquet_dir=tmp_path / "pq",
        samples_dir=samples_dir,
        use_sample=True,
        config=cfg,
    )
    assert src_kind == SourceKind.SYNTHETIC
    sf = create_session_factory(db_url)
    repo = SQLAlchemyStoreRepository(sf)
    s1_rows = repo.list_detectability(
        Scope(user_id="mgr1", role=Role.STORE_MANAGER, allowed_store_ids=frozenset({"STR-01"}))
    )
    assert len(s1_rows) == 3
    assert {r.store_id for r in s1_rows} == {"STR-01"}
    s1_by_sku = {r.sku_id: r for r in s1_rows}
    assert s1_by_sku["SKU-NEW"].is_blind_spot is True
    assert s1_by_sku["SKU-NEW"].days_to_detect is None
    assert s1_by_sku["SKU-FAST"].is_blind_spot is False
    empty_rows = repo.list_detectability(
        Scope(user_id="none", role=Role.REGIONAL_ANALYST, allowed_store_ids=frozenset())
    )
    assert empty_rows == []
