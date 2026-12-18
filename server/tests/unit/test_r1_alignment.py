"""CI-safe tests for R1 alignment (format, outage ffill, closed days, slot fill, as-of)."""

from __future__ import annotations

import csv
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq
from app.domain.models import SourceKind
from app.repositories.sqlite import SQLAlchemySystemMetadataRepository, create_session_factory
from app.services.ingest import ingest_r1_pack
from cli.seed_synthetic import _run_migrations
from cli.submit import export_submission_csv, load_submission_format, run_submit
from engine.config import EngineConfig
from engine.evaluation.local_scorer import TruthEvalRow, evaluate_predictions
from engine.filter import run_filter_replay
from engine.pipeline import EngineCandidate, run_store_pipeline
from engine.typology import to_official_predicted_type


def test_type_mapping_matches_official_allowed_set() -> None:
    """Internal typology labels map cleanly to `evaluate.py`'s allowed enum set."""
    assert to_official_predicted_type("phantom") == "phantom"
    assert to_official_predicted_type("misplaced") == "misplaced"
    assert to_official_predicted_type("delisted_or_range") == "delisted"
    assert to_official_predicted_type("delisted") == "delisted"
    assert to_official_predicted_type("demand_drop") == ""
    assert to_official_predicted_type("data_gap") == ""
    assert to_official_predicted_type("insufficient_evidence") == ""


def test_submission_csv_format_and_reason_only_formula_neutralisation(tmp_path: Path) -> None:
    """Exported CSV obeys `evaluate.py` headers and neutralises `reason` only, never IDs."""
    fmt = load_submission_format()
    out_csv = tmp_path / "r1.csv"
    cands = [
        EngineCandidate(
            store_id="-STR-001",
            sku_id="=SKU-002",
            candidate_date=date(2026, 9, 3),
            rank=1,
            score=0.875,
            candidate_type="delisted_or_range",
            predicted_type="delisted",
            scope_flag="store_local",
            reason='=HYPERLINK("bad")',
            silent_days=5,
            expected_daily=2.0,
            expected_lost_units=10.0,
            last_on_hand=7.0,
        )
    ]
    written = export_submission_csv(cands, out_csv, fmt)
    assert written == 1
    with out_csv.open("r", encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    assert rows[0]["store_id"] == "-STR-001"
    assert rows[0]["sku_id"] == "=SKU-002"
    assert rows[0]["reason"].startswith("'=")
    assert rows[0]["predicted_type"] == "delisted"


def test_causal_outage_carry_forward_and_closed_store_day_immunity() -> None:
    """Missing `on_hand` carries D-1 reading forward; whole-store zero-sale days add no silence."""
    cfg = EngineConfig(closed_day_min_skus=10)
    n_skus = 12
    n_days = 24
    start = date(2026, 5, 1)
    dates = [start + timedelta(days=i) for i in range(n_days)]
    sku_ids = [f"SKU_{i:02d}" for i in range(n_skus)]

    sales = np.full((n_skus, n_days), 3.0, dtype=np.float64)
    on_hand = np.full((n_skus, n_days), 10.0, dtype=np.float64)
    recorded = np.ones((n_skus, n_days), dtype=bool)

    # SKU 0 goes silent days 15..20; day 17 has a whole-store on_hand feed outage (NaN)
    sales[0, 15:21] = 0.0
    on_hand[:, 17] = np.nan

    # SKU 1 had genuine stock-out on day 15 followed by outage NaN on day 16 -> must stay OOS!
    sales[1, 15:18] = 0.0
    on_hand[1, 15] = 0.0
    on_hand[1, 16] = np.nan

    # Day 19 is a closed store day across all 12 SKUs (0 units sold everywhere)
    sales[:, 19] = 0.0

    exp_d = np.full((n_skus, n_days), 3.0, dtype=np.float64)
    disp = np.full((n_skus, n_days), 2.0, dtype=np.float64)
    abstain = np.zeros((n_skus, n_days), dtype=bool)

    replay = run_filter_replay(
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

    # Outage on day 17 carried forward stock=10 for SKU 0, so silent_days incremented to 3
    assert replay.silent_days[0, 17] == 3
    assert replay.posterior_phantom[0, 17] > replay.posterior_phantom[0, 16]
    # Outage on day 16 for SKU 1 kept stock=0 -> not phantom evidence
    assert replay.silent_days[1, 16] == 0
    assert replay.posterior_phantom[1, 16] <= cfg.filter_initial_prior + 1e-12
    # Closed store-day 19 added 0 silent days for healthy SKUs and did not advance SKU 0's silence
    assert replay.silent_days[2, 19] == 0
    assert replay.silent_days[0, 19] == replay.silent_days[0, 18]


def test_official_slot_fill_fills_all_20_when_20_skus_have_stock() -> None:
    """Official export fills all 20 slots if >=20 SKUs have on_hand > 0 on D-1."""
    cfg_prod = EngineConfig(official_slot_fill=False)
    cfg_off = EngineConfig(official_slot_fill=True)
    n_skus = 25
    n_days = 16
    start = date(2026, 6, 1)
    dates = [start + timedelta(days=i) for i in range(n_days)]
    sku_ids = [f"SKU_{i:02d}" for i in range(n_skus)]

    sales = np.full((n_skus, n_days), 2.0, dtype=np.float64)
    on_hand = np.full((n_skus, n_days), 8.0, dtype=np.float64)
    recorded = np.ones((n_skus, n_days), dtype=bool)
    # Only 2 SKUs actually go silent; remaining 23 are active positive-stock SKUs
    sales[:2, 11:15] = 0.0

    prod_res = run_store_pipeline(
        store_id="S1",
        dates=dates,
        sku_ids=sku_ids,
        units_sold=sales,
        on_hand=on_hand,
        recorded=recorded,
        config=cfg_prod,
    )
    off_res = run_store_pipeline(
        store_id="S1",
        dates=dates,
        sku_ids=sku_ids,
        units_sold=sales,
        on_hand=on_hand,
        recorded=recorded,
        config=cfg_off,
    )
    target = dates[15]
    prod_day = [c for c in prod_res.candidates if c.candidate_date == target]
    off_day = [c for c in off_res.candidates if c.candidate_date == target]
    assert len(prod_day) == 2
    assert len(off_day) == 20
    assert [c.rank for c in off_day] == list(range(1, 21))
    assert [c.sku_id for c in off_day[:2]] == [c.sku_id for c in prod_day]
    assert all(c.score < cfg_off.filter_min_score_threshold for c in off_day[2:])


def test_local_scorer_fixed_k20_denominator_and_type_rules() -> None:
    """`local_scorer` uses fixed hits/20, phantom+misplaced hits, and delisted miss."""
    d1, d2 = date(2026, 6, 4), date(2026, 6, 5)
    truth_rows = [
        TruthEvalRow(d1, "S1", "K_PHANTOM", "phantom", "E1"),
        TruthEvalRow(d1, "S1", "K_MISPLACED", "misplaced", "E2"),
        TruthEvalRow(d1, "S1", "K_DELISTED", "delisted", "E3"),
        TruthEvalRow(d2, "S2", "K_OTHER", "phantom", "E4"),
    ]
    # 4 truth store-days: (d1,S1), (d1,S2), (d2,S1), (d2,S2)
    # Only predict 3 items for (d1,S1), none elsewhere: 2 hits / 20 on (d1,S1), 0 elsewhere
    preds = {(d1, "S1"): ["K_PHANTOM", "K_MISPLACED", "K_DELISTED"]}
    ptypes = {
        (d1, "S1", "K_PHANTOM"): "phantom",
        (d1, "S1", "K_MISPLACED"): "misplaced",
        (d1, "S1", "K_DELISTED"): "delisted",
    }
    res = evaluate_predictions(
        predictions_by_store_day=preds,
        positives_by_store_day={},
        truth_rows=truth_rows,
        predicted_types=ptypes,
    )
    assert res.store_days_evaluated == 4
    assert res.store_days_missing == 3
    assert abs(res.precision_at_k - ((2.0 / 20.0) / 4.0)) < 1e-9
    assert abs(res.share_of_flags_on_delisted - (1.0 / 3.0)) < 1e-9
    assert res.type_accuracy == 1.0
    assert abs(res.recall - (2.0 / 3.0)) < 1e-9


def test_as_of_truncation_matches_full_run_and_role_ingest(tmp_path: Path) -> None:
    """Truncated as-of data matches full run; role ingest skips truth/samples."""
    data_dir = tmp_path / "r1_data"
    data_dir.mkdir()
    stores = ["STR-01", "STR-02"]
    skus = [f"SKU-{i:02d}" for i in range(25)]
    # Cover late August through 2026-09-20 (inside official test window)
    start = date(2026, 8, 20)
    n_days = 32
    dates = [start + timedelta(days=i) for i in range(n_days)]
    rng = np.random.default_rng(7)

    rows_d, rows_s, rows_k, rows_u, rows_oh, rows_p = [], [], [], [], [], []
    for d in dates:
        for sid in stores:
            for k_idx, kid in enumerate(skus):
                u = 0 if (k_idx == 0 and d >= date(2026, 9, 5)) else int(rng.poisson(2.5))
                oh = 8 if (k_idx == 0 and d >= date(2026, 9, 5)) else int(rng.integers(2, 20))
                rows_d.append(d)
                rows_s.append(sid)
                rows_k.append(kid)
                rows_u.append(u)
                rows_oh.append(oh)
                rows_p.append(int(rng.random() < 0.1))

    full_pq = data_dir / "daily_sales_inventory.parquet"
    pq.write_table(
        pa.table(
            {
                "date": pa.array(rows_d, type=pa.date32()),
                "store_id": pa.array(rows_s, type=pa.string()),
                "sku_id": pa.array(rows_k, type=pa.string()),
                "units_sold": pa.array(rows_u, type=pa.int64()),
                "on_hand_eod": pa.array(rows_oh, type=pa.int64()),
                "on_promo": pa.array(rows_p, type=pa.int64()),
            }
        ),
        full_pq,
    )
    with (data_dir / "store_master.csv").open("w", encoding="utf-8", newline="") as h:
        w = csv.writer(h)
        w.writerow(
            ["store_id", "store_name", "format", "region", "size_sqft", "city_tier", "label_split"]
        )
        for sid in stores:
            w.writerow([sid, f"Saffron {sid}", "Market", "South", 12000, 1, "test_hidden"])
    with (data_dir / "sku_master.csv").open("w", encoding="utf-8", newline="") as h:
        w = csv.writer(h)
        w.writerow(
            [
                "sku_id",
                "sku_name",
                "category",
                "sub_category",
                "brand",
                "unit_price_inr",
                "unit_cost_inr",
                "unit_margin_inr",
                "shelf_life_class",
                "case_pack",
            ]
        )
        for kid in skus:
            w.writerow([kid, kid, "Dairy", "Milk", "Saffron", 60.0, 45.0, 15.0, "short", 6])
    # Add decoy/label files that role-based ingest MUST skip as observations
    (data_dir / "daily_sales_inventory_sample_2stores.csv").write_text(
        "date,store_id,sku_id,units_sold,on_hand_eod,on_promo\n2026-09-01,STR-01,SKU-00,1,5,0\n",
        encoding="utf-8",
    )
    (data_dir / "dev_truth.csv").write_text(
        "date,store_id,sku_id,label_type,episode_id\n", encoding="utf-8"
    )

    ci_clean_cfg = EngineConfig(learned_model_filename="__ci_missing_model__.json")
    full_test_csv = tmp_path / "full_test.csv"
    run_submit(
        data_dir=data_dir,
        test_output_path=full_test_csv,
        dev_output_path=tmp_path / "full_dev.csv",
        run_official_eval=False,
        config=ci_clean_cfg,
    )

    # Create a physically truncated parquet folder ending on 2026-09-12
    trunc_dir = tmp_path / "r1_trunc"
    trunc_dir.mkdir()
    (trunc_dir / "store_master.csv").write_text(
        (data_dir / "store_master.csv").read_text(encoding="utf-8"), encoding="utf-8"
    )
    (trunc_dir / "sku_master.csv").write_text(
        (data_dir / "sku_master.csv").read_text(encoding="utf-8"), encoding="utf-8"
    )
    cutoff = date(2026, 9, 12)
    mask = [d <= cutoff for d in rows_d]
    pq.write_table(
        pa.table(
            {
                "date": pa.array(
                    [d for d, m in zip(rows_d, mask, strict=True) if m], type=pa.date32()
                ),
                "store_id": pa.array(
                    [s for s, m in zip(rows_s, mask, strict=True) if m], type=pa.string()
                ),
                "sku_id": pa.array(
                    [k for k, m in zip(rows_k, mask, strict=True) if m], type=pa.string()
                ),
                "units_sold": pa.array(
                    [u for u, m in zip(rows_u, mask, strict=True) if m], type=pa.int64()
                ),
                "on_hand_eod": pa.array(
                    [o for o, m in zip(rows_oh, mask, strict=True) if m], type=pa.int64()
                ),
                "on_promo": pa.array(
                    [p for p, m in zip(rows_p, mask, strict=True) if m], type=pa.int64()
                ),
            }
        ),
        trunc_dir / "daily_sales_inventory.parquet",
    )

    trunc_test_csv = tmp_path / "trunc_test.csv"
    run_submit(
        data_dir=trunc_dir,
        test_output_path=trunc_test_csv,
        dev_output_path=tmp_path / "trunc_dev.csv",
        run_official_eval=False,
        config=ci_clean_cfg,
    )

    with full_test_csv.open("r", encoding="utf-8") as h:
        full_rows = [r for r in csv.DictReader(h) if r["date"] <= "2026-09-13"]
    with trunc_test_csv.open("r", encoding="utf-8") as h:
        trunc_rows = list(csv.DictReader(h))

    # Window day 2026-09-13 (D-1 = 2026-09-12 present) must appear and match full run identically!
    assert any(r["date"] == "2026-09-13" for r in trunc_rows)
    assert trunc_rows == full_rows

    # Also test role-based ingest into DB skipped sample + dev_truth
    db_path = tmp_path / "r1_ingest.db"
    db_url = f"sqlite:///{db_path.as_posix()}"
    _run_migrations(db_url)
    sf = create_session_factory(db_url)
    meta_repo = SQLAlchemySystemMetadataRepository(sf)
    summary = ingest_r1_pack(
        data_dir,
        metadata_repo=meta_repo,
        raw_store_dir=tmp_path / "raw_store",
        parquet_dir=tmp_path / "pq_out",
        reports_dir=tmp_path / "rep",
        source_kind=SourceKind.REAL,
    )
    assert "skipped_by_role" in summary["daily_sales_inventory_sample_2stores.csv"]
    assert "skipped_by_role" in summary["dev_truth.csv"]
    out_obs = pq.read_table(tmp_path / "pq_out" / "observations_real.parquet")
    assert out_obs.num_rows == len(rows_d)
