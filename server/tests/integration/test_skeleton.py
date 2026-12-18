"""Integration and invariant tests for the Prompt 4B walking skeleton."""

from __future__ import annotations

import csv
from collections import Counter
from datetime import date, timedelta
from pathlib import Path

from app.main import create_app
from app.repositories.sqlite import create_session_factory
from cli.create_admin import create_admin_interactive
from cli.detect_basic import run_detect_basic
from cli.submit import run_submit
from engine.baseline import BaselineConfig, BaselineObservation, score_store_observations
from fastapi.testclient import TestClient


def test_baseline_causality_stockout_and_missing_invariants() -> None:
    """Baseline detector obeys causality, stock-out immunity, and missing != zero."""
    base_day = date(2026, 11, 1)
    obs: list[BaselineObservation] = []
    # 14 days of steady demand (4/day), then 4 silent days with on_hand=8
    for i in range(18):
        d = base_day + timedelta(days=i)
        sold = 4.0 if i < 14 else 0.0
        obs.append(BaselineObservation(obs_date=d, sku_id="SKU_FAST", units_sold=sold, on_hand=8.0))
        # SKU_STOCKOUT has on_hand=0 on silent days -> must never be flagged
        obs.append(
            BaselineObservation(
                obs_date=d,
                sku_id="SKU_STOCKOUT",
                units_sold=sold,
                on_hand=8.0 if i < 14 else 0.0,
            )
        )

    target_day = base_day + timedelta(days=18)
    obs.append(
        BaselineObservation(obs_date=target_day, sku_id="SKU_FAST", units_sold=5.0, on_hand=8.0)
    )
    obs.append(
        BaselineObservation(obs_date=target_day, sku_id="SKU_STOCKOUT", units_sold=0.0, on_hand=8.0)
    )

    cands_base = score_store_observations(store_id="S1", observations=obs)
    day_18_base = [c for c in cands_base if c.candidate_date == target_day]
    assert [c.sku_id for c in day_18_base] == ["SKU_FAST"]

    # Perturb day >= target_day: day target_day must be byte-identical (causality)
    obs_perturbed = [
        BaselineObservation(obs_date=o.obs_date, sku_id=o.sku_id, units_sold=999.0, on_hand=0.0)
        if o.obs_date >= target_day
        else o
        for o in obs
    ] + [
        BaselineObservation(
            obs_date=target_day + timedelta(days=1),
            sku_id="SKU_NEW",
            units_sold=0.0,
            on_hand=100.0,
        )
    ]
    cands_perturbed = score_store_observations(store_id="S1", observations=obs_perturbed)
    day_18_perturbed = [c for c in cands_perturbed if c.candidate_date == target_day]
    assert day_18_perturbed == day_18_base

    # Removing a silent row (making it "no record") must never increase suspicion score
    obs_missing = [
        o
        for o in obs
        if not (o.sku_id == "SKU_FAST" and o.obs_date == base_day + timedelta(days=16))
    ]
    cands_missing = score_store_observations(store_id="S1", observations=obs_missing)
    day_18_missing = [c for c in cands_missing if c.candidate_date == target_day]
    assert day_18_missing[0].score <= day_18_base[0].score


def test_submit_and_daily_list_api_end_to_end(tmp_path: Path) -> None:
    """Submission CSV runs DB-free with predicted_type + local scorer, and DB API serves <=20."""
    repo_root = Path(__file__).resolve().parents[3]
    db_path = tmp_path / "skeleton.db"
    db_url = f"sqlite:///{db_path.as_posix()}"
    submission_path = tmp_path / "R1_predictions_sample.csv"

    rows_written, _dev_rows, eval_result, scorer_msg = run_submit(
        samples_dir=repo_root / "data" / "samples",
        test_output_path=submission_path,
        use_sample=True,
    )

    assert rows_written > 0
    assert submission_path.is_file()
    assert eval_result is not None
    assert 0.0 <= eval_result.precision_at_k <= 1.0
    assert 0.0 <= eval_result.recall <= 1.0
    assert "precision@20=" in scorer_msg

    with submission_path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        assert reader.fieldnames == [
            "date",
            "store_id",
            "sku_id",
            "rank",
            "confidence",
            "reason",
            "predicted_type",
        ]
        counts: Counter[tuple[str, str]] = Counter()
        for row in reader:
            counts[(row["date"], row["store_id"])] += 1
            assert 1 <= int(row["rank"]) <= 20
            assert 0.0 <= float(row["confidence"]) <= 1.0
            assert row["reason"]
            assert row["predicted_type"] in {"phantom", "misplaced", "delisted", ""}
    assert all(cnt <= 20 for cnt in counts.values())

    # Configurable export headers: changing YAML changes exported headers without code changes
    custom_fmt = tmp_path / "custom_format.yaml"
    custom_fmt.write_text(
        "version: 1\n"
        "status: verified\n"
        "max_per_store_day: 20\n"
        "columns:\n"
        "  - field: date\n    header: day\n"
        "  - field: store_id\n    header: store\n"
        "  - field: sku_id\n    header: sku\n"
        "  - field: confidence\n    header: score\n"
        "  - field: reason\n    header: explanation\n",
        encoding="utf-8",
    )
    custom_csv = tmp_path / "custom_submission.csv"
    run_submit(
        samples_dir=repo_root / "data" / "samples",
        test_output_path=custom_csv,
        use_sample=True,
        format_path=custom_fmt,
        run_official_eval=False,
    )
    with custom_csv.open("r", encoding="utf-8", newline="") as handle:
        custom_reader = csv.DictReader(handle)
        assert custom_reader.fieldnames == ["day", "store", "sku", "score", "explanation"]

    # Populate DB via detect_basic and verify scoped walking skeleton API returns <=20 rows
    run_detect_basic(
        database_url=db_url,
        parquet_dir=repo_root / "data" / "parquet",
        samples_dir=repo_root / "data" / "samples",
        use_sample=True,
    )
    sf = create_session_factory(db_url)
    prompts = iter(["skeleton_admin"])
    secrets = iter(["Skeleton!Admin#2026", "Skeleton!Admin#2026"])
    create_admin_interactive(
        sf,
        prompt_fn=lambda _p: next(prompts),
        secret_fn=lambda _p: next(secrets),
    )
    with TestClient(create_app(session_factory=sf)) as client:
        assert client.get("/v1/stores").status_code == 401
        login_resp = client.post(
            "/v1/auth/login",
            json={"username": "skeleton_admin", "password": "Skeleton!Admin#2026"},
            headers={
                "Origin": "http://localhost:3000",
                "X-Requested-With": "XMLHttpRequest",
            },
        )
        assert login_resp.status_code == 200
        stores_resp = client.get("/v1/stores")
        assert stores_resp.status_code == 200
        stores_data = stores_resp.json()["stores"]
        assert len(stores_data) == 3

        first_store = stores_data[0]["store_id"]
        list_resp = client.get(f"/v1/stores/{first_store}/daily-list")
        assert list_resp.status_code == 200
        body = list_resp.json()
        assert body["store_id"] == first_store
        assert 1 <= len(body["items"]) <= 20
        assert body["items"][0]["rank"] == 1
        assert body["items"][0]["reason"]
        _ = BaselineConfig()
