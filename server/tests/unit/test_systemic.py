"""Unit and integration tests for Prompt 7A systemic router (`engine/systemic.py`)."""

from __future__ import annotations

import csv
from datetime import date, timedelta
from pathlib import Path

import numpy as np
from app.domain.models import SourceKind
from app.domain.scope import Role, Scope
from app.repositories.sqlite import (
    SQLAlchemyStoreRepository,
    SQLAlchemySystemMetadataRepository,
    create_session_factory,
)
from cli.detect_basic import run_detect_basic
from engine.config import EngineConfig
from engine.demand import ChainSignalAccumulator
from engine.optimise import OptimiseCandidate, rank_candidates
from engine.pipeline import run_store_pipeline
from engine.systemic import (
    SystemicSignalAccumulator,
    collect_store_morning_systemic_inputs,
)


def _build_multi_store_panel(
    *,
    store_ids: list[str],
    sku_ids: list[str],
    n_days: int = 35,
    systemic_sku: str = "SKU-SYS",
    systemic_stores: set[str] | None = None,
    stocked_stores_by_sku: dict[str, set[str]] | None = None,
    local_phantom: tuple[str, str] | None = None,
    silence_start_idx: int = 24,
) -> tuple[
    list[date],
    dict[str, tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]],
]:
    start = date(2026, 6, 1)
    dates = [start + timedelta(days=i) for i in range(n_days)]
    rng = np.random.default_rng(123)
    sys_set = systemic_stores or set()

    panel: dict[str, tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]] = {}
    n_skus = len(sku_ids)
    for sid in store_ids:
        u = np.zeros((n_skus, n_days), dtype=np.float64)
        oh = np.zeros((n_skus, n_days), dtype=np.float64)
        op = np.zeros((n_skus, n_days), dtype=bool)
        rec = np.zeros((n_skus, n_days), dtype=bool)

        for k_i, kid in enumerate(sku_ids):
            if stocked_stores_by_sku is not None and kid in stocked_stores_by_sku:
                if sid not in stocked_stores_by_sku[kid]:
                    continue
            for d_i in range(n_days):
                rec[k_i, d_i] = True
                is_sys_silent = kid == systemic_sku and sid in sys_set and d_i >= silence_start_idx
                is_loc_silent = (
                    local_phantom is not None
                    and sid == local_phantom[0]
                    and kid == local_phantom[1]
                    and d_i >= silence_start_idx
                )
                if is_sys_silent or is_loc_silent:
                    u[k_i, d_i] = 0.0
                    oh[k_i, d_i] = 12.0
                else:
                    u[k_i, d_i] = float(max(2, rng.poisson(3.0)))
                    oh[k_i, d_i] = float(rng.integers(5, 25))
        panel[sid] = (u, oh, op, rec)
    return dates, panel


def _run_systemic_over_panel(
    *,
    dates: list[date],
    store_ids: list[str],
    sku_ids: list[str],
    panel: dict[str, tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]],
    cfg: EngineConfig,
) -> tuple[object, object]:
    ch_acc = ChainSignalAccumulator(dates=dates, sku_ids=sku_ids, config=cfg)
    for sid in store_ids:
        u, oh, _op, rec = panel[sid]
        ch_acc.add_store(store_format="Market", units_sold=u, on_hand=oh, recorded=rec)
    cs = ch_acc.build()

    sys_acc = SystemicSignalAccumulator(dates=dates, sku_ids=sku_ids, config=cfg)
    for sid in store_ids:
        u, oh, op, rec = panel[sid]
        post_b, sil_b, oh_b, lost_b, elig_b = collect_store_morning_systemic_inputs(
            dates=dates,
            sku_ids=sku_ids,
            store_format="Market",
            units_sold=u,
            on_hand=oh,
            recorded=rec,
            on_promo=op,
            chain_signals=cs,
            config=cfg,
        )
        sys_acc.add_store(
            store_id=sid,
            recorded=rec,
            units_sold=u,
            on_hand=oh,
            posterior_before_day=post_b,
            silent_days_before_day=sil_b,
            last_on_hand_before_day=oh_b,
            expected_lost_before_day=lost_b,
            eligible_mask=elig_b,
        )
    return cs, sys_acc


def test_systemic_never_in_store_lists_and_written_to_hq_table(tmp_path: Path) -> None:
    """Systemic SKUs leave store candidate lists and populate `systemic_issues` with provenance."""
    cfg = EngineConfig(
        systemic_router_enabled=True,
        systemic_share_threshold=0.50,
        systemic_min_duration_days=3,
        systemic_min_stocking_stores=3,
        systemic_min_affected_stores=2,
        systemic_high_posterior=0.70,
        official_slot_fill=False,
    )
    stores = [f"S{i:03d}" for i in range(1, 6)]
    skus = ["SKU-SYS", "SKU-LOC", "SKU-OK"]
    dates, panel = _build_multi_store_panel(
        store_ids=stores,
        sku_ids=skus,
        systemic_sku="SKU-SYS",
        systemic_stores={"S001", "S002", "S003", "S004"},
        local_phantom=("S001", "SKU-LOC"),
        silence_start_idx=22,
    )
    cs, sys_acc = _run_systemic_over_panel(
        dates=dates, store_ids=stores, sku_ids=skus, panel=panel, cfg=cfg
    )
    sys_res = sys_acc.build()  # type: ignore[attr-defined]
    late_day = dates[-1]
    assert "SKU-SYS" in sys_res.systemic_skus_by_date.get(late_day, frozenset())
    assert "SKU-LOC" not in sys_res.systemic_skus_by_date.get(late_day, frozenset())

    # Verify SKU-SYS NEVER appears in any store's ranked list while SKU-LOC stays in S001
    emit = frozenset({late_day})
    for sid in stores:
        u, oh, op, rec = panel[sid]
        res = run_store_pipeline(
            store_id=sid,
            dates=dates,
            sku_ids=skus,
            units_sold=u,
            on_hand=oh,
            recorded=rec,
            on_promo=op,
            store_format="Market",
            chain_signals=cs,  # type: ignore[arg-type]
            systemic_skus_by_date=sys_res.systemic_skus_by_date,
            config=cfg,
            official_slot_fill=False,
            emit_dates=emit,
        )
        listed_skus = {c.sku_id for c in res.candidates}
        assert "SKU-SYS" not in listed_skus
        if sid == "S001":
            assert "SKU-LOC" in listed_skus

    # Also verify full SQLite persistence via CLI run_detect_basic
    samples_dir = tmp_path / "samples"
    samples_dir.mkdir()
    with (samples_dir / "stores_sample.csv").open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["store_id", "name", "store_format", "region", "timezone"])
        for sid in stores:
            w.writerow([sid, sid, "Market", "South", "Asia/Kolkata"])
    with (samples_dir / "skus_sample.csv").open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["sku_id", "name", "category", "unit_price", "unit_margin"])
        for kid in skus:
            w.writerow([kid, kid, "Dairy", "100", "25"])
    with (samples_dir / "observations_sample.csv").open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["date", "store_id", "sku_id", "units_sold", "on_hand", "on_promo"])
        for sid in stores:
            u, oh, _op, rec = panel[sid]
            for d_i, d in enumerate(dates):
                for k_i, kid in enumerate(skus):
                    if rec[k_i, d_i]:
                        w.writerow(
                            [d.isoformat(), sid, kid, int(u[k_i, d_i]), int(oh[k_i, d_i]), 0]
                        )

    db_url = f"sqlite:///{(tmp_path / 'sys.db').as_posix()}"
    source_kind, db_cands = run_detect_basic(
        database_url=db_url,
        parquet_dir=tmp_path / "pq",
        samples_dir=samples_dir,
        use_sample=True,
        config=cfg,
    )
    assert source_kind == SourceKind.SYNTHETIC
    sf = create_session_factory(db_url)
    meta_repo = SQLAlchemySystemMetadataRepository(sf)
    scoped_repo = SQLAlchemyStoreRepository(sf)

    hq_issues = meta_repo.list_systemic_issues()
    assert hq_issues
    late_sys = [iss for iss in hq_issues if iss.issue_date == late_day and iss.sku_id == "SKU-SYS"]
    assert len(late_sys) == 1
    assert late_sys[0].affected_store_count == 4
    assert set(late_sys[0].affected_store_ids) == {"S001", "S002", "S003", "S004"}
    assert late_sys[0].onset_date is not None
    assert late_sys[0].estimated_lost_units > 0.0

    # Assert intersection between HQ systemic issues and store candidate lists is empty
    hq_keys = {(iss.issue_date, iss.sku_id) for iss in hq_issues}
    admin_scope = Scope(user_id="admin", role=Role.ADMIN, allowed_store_ids=frozenset(stores))
    all_store_cands = scoped_repo.list_candidates(admin_scope)
    assert all((c.candidate_date, c.sku_id) not in hq_keys for c in all_store_cands)
    assert all((c.candidate_date, c.sku_id) not in hq_keys for c in db_cands)


def test_single_store_problem_never_marked_systemic() -> None:
    """A phantom isolated to 1 store is never marked systemic (even if only 1 store stocks it)."""
    cfg = EngineConfig(
        systemic_router_enabled=True,
        systemic_share_threshold=0.50,
        systemic_min_duration_days=2,
        systemic_min_stocking_stores=3,
        systemic_min_affected_stores=2,
    )
    # Case A: stocked in 5 stores, silent only in S001
    stores = [f"S{i:03d}" for i in range(1, 6)]
    skus = ["SKU-ONLY-ONE", "SKU-SOLE-STOCK"]
    dates, panel = _build_multi_store_panel(
        store_ids=stores,
        sku_ids=skus,
        systemic_sku="SKU-NONE",
        local_phantom=("S001", "SKU-ONLY-ONE"),
        stocked_stores_by_sku={"SKU-SOLE-STOCK": {"S001"}},
        silence_start_idx=20,
    )
    # Also make SKU-SOLE-STOCK silent in S001 (100% of 1 stocking store, still NOT systemic)
    panel["S001"][0][1, 20:] = 0.0
    panel["S001"][1][1, 20:] = 10.0

    _cs, sys_acc = _run_systemic_over_panel(
        dates=dates, store_ids=stores, sku_ids=skus, panel=panel, cfg=cfg
    )
    res = sys_acc.build()  # type: ignore[attr-defined]
    assert len(res.issues) == 0


def test_few_store_sku_judged_strictly_against_stocking_stores() -> None:
    """A SKU stocked in 4 of 20 stores goes systemic when 3/4 stocking stores fail (75% != 15%)."""
    cfg = EngineConfig(
        systemic_router_enabled=True,
        systemic_share_threshold=0.50,
        systemic_min_duration_days=3,
        systemic_min_stocking_stores=3,
        systemic_min_affected_stores=2,
        systemic_high_posterior=0.70,
    )
    stores = [f"S{i:03d}" for i in range(1, 21)]
    stocking = {"S001", "S002", "S003", "S004"}
    dates, panel = _build_multi_store_panel(
        store_ids=stores,
        sku_ids=["SKU-NICHE", "SKU-COMMON"],
        systemic_sku="SKU-NICHE",
        systemic_stores={"S001", "S002", "S003"},  # 3 of 4 stocking = 75%, 3 of 20 total = 15%
        stocked_stores_by_sku={"SKU-NICHE": stocking},
        silence_start_idx=23,
    )
    _cs, sys_acc = _run_systemic_over_panel(
        dates=dates, store_ids=stores, sku_ids=["SKU-NICHE", "SKU-COMMON"], panel=panel, cfg=cfg
    )
    cal = sys_acc.calibrate_thresholds_before(cutoff_date=dates[25])  # type: ignore[attr-defined]
    assert 0.35 <= cal.share_threshold <= 0.85

    res = sys_acc.build()  # type: ignore[attr-defined]
    late_issues = [i for i in res.issues if i.issue_date == dates[-1] and i.sku_id == "SKU-NICHE"]
    assert len(late_issues) == 1
    assert late_issues[0].stocking_store_count == 4
    assert late_issues[0].affected_store_count == 3
    assert late_issues[0].affected_share == 0.75


def test_optimise_switch_controls_systemic_demotion_and_causality() -> None:
    """When systemic_router_enabled=False, candidate stays eligible; ON excludes it cleanly."""
    cands = [
        OptimiseCandidate(sku_id="SKU-SYS", p_wrong_shelf=0.99, silent_days=10),
        OptimiseCandidate(sku_id="SKU-LOC", p_wrong_shelf=0.80, silent_days=5),
    ]
    res_on = rank_candidates(
        cands,
        systemic_skus={"SKU-SYS"},
        config=EngineConfig(systemic_router_enabled=True),
    )
    assert [c.sku_id for c in res_on.choices] == ["SKU-LOC"]

    res_off = rank_candidates(
        cands,
        systemic_skus={"SKU-SYS"},
        config=EngineConfig(systemic_router_enabled=False),
    )
    assert [c.sku_id for c in res_off.choices] == ["SKU-SYS", "SKU-LOC"]
