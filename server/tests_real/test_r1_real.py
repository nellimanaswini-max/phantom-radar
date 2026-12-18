"""Real official R1 pack verification tests (run via `make verify-real`, skipped in CI)."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

from app.domain.models import SourceKind
from app.repositories.sqlite import (
    SQLAlchemyAuditRepository,
    SQLAlchemySystemMetadataRepository,
    create_session_factory,
)
from app.services.ingest import ingest_r1_pack
from app.settings import resolve_r1_data_dir
from cli.backtest import OFFICIAL_DATASET_NAME
from cli.seed_synthetic import _run_migrations
from cli.submit import run_submit
from engine.evaluation.local_scorer import evaluate_csv_files
from engine.evaluation.runner import run_official_evaluate


def test_real_submission_evaluate_py_and_local_scorer_parity() -> None:
    """Official `evaluate.py` exits 0 with 0 missing store-days and matches `local_scorer`."""
    repo_root = Path(__file__).resolve().parents[2]
    data_dir = resolve_r1_data_dir()
    eval_py = repo_root / "data" / "raw" / "evaluate.py"
    dev_truth = data_dir / "dev_truth.csv"
    assert eval_py.is_file(), f"Missing {eval_py}"
    assert dev_truth.is_file(), f"Missing {dev_truth}"

    test_out = repo_root / "submission" / "R1_predictions.csv"
    dev_out = repo_root / "reports" / "R1_predictions_dev.csv"
    score_json = repo_root / "reports" / "r1_dev_score.json"

    test_rows, dev_rows, local_res, _msg = run_submit(
        data_dir=data_dir,
        test_output_path=test_out,
        dev_output_path=dev_out,
        raw_root=repo_root / "data" / "raw",
        run_official_eval=True,
    )
    assert test_rows == 25 * 28 * 20
    assert dev_rows == 25 * 91 * 20
    assert local_res is not None

    proc = subprocess.run(  # noqa: S603
        [
            sys.executable,
            str(eval_py),
            "--submission",
            str(dev_out),
            "--truth",
            str(dev_truth),
            "--out",
            str(score_json),
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    assert proc.returncode == 0
    official = json.loads(score_json.read_text(encoding="utf-8"))
    par_res = evaluate_csv_files(
        submission_path_str=str(dev_out),
        truth_path_str=str(dev_truth),
        source_label="real",
    )

    assert official["n_store_days_missing"] == 0
    assert par_res.store_days_missing == official["n_store_days_missing"]
    assert par_res.store_days_evaluated == official["n_store_days_scored"]
    assert round(par_res.precision_at_k, 6) == official["primary_score"]
    assert round(par_res.ceiling_precision_at_k, 6) == official["ceiling_precision_at_20"]
    assert round(par_res.recall, 6) == official["row_recall"]
    assert round(par_res.episode_recall, 6) == official["episode_recall"]
    assert (
        round(par_res.share_of_flags_on_delisted, 6)
        == official["share_of_flags_on_delisted_decoys"]
    )


def test_real_vectorised_ingest_and_idempotency(tmp_path: Path) -> None:
    """Ingesting the 7.97M official R1 pack loads masters cleanly and skips samples/truth."""
    data_dir = resolve_r1_data_dir()
    db_path = tmp_path / "verify_real_ingest.db"
    db_url = f"sqlite:///{db_path.as_posix()}"
    _run_migrations(db_url)
    sf = create_session_factory(db_url)
    meta_repo = SQLAlchemySystemMetadataRepository(sf)
    audit_repo = SQLAlchemyAuditRepository(sf)

    summary = ingest_r1_pack(
        data_dir,
        metadata_repo=meta_repo,
        audit_repo=audit_repo,
        raw_store_dir=tmp_path / "raw_store",
        parquet_dir=tmp_path / "parquet",
        reports_dir=tmp_path / "reports",
        source_kind=SourceKind.REAL,
    )
    assert "completed" in summary["daily_sales_inventory.parquet"]
    assert "skipped_by_role" in summary["daily_sales_inventory_sample_2stores.csv"]
    assert "skipped_by_role" in summary["dev_truth.csv"]
    assert len(meta_repo.list_all_store_ids()) == 25
    assert len(meta_repo.list_skus()) == 800
    assert (tmp_path / "parquet" / "observations_real.parquet").is_file()

    # Second run must be idempotent no-op
    summary2 = ingest_r1_pack(
        data_dir,
        metadata_repo=meta_repo,
        audit_repo=audit_repo,
        raw_store_dir=tmp_path / "raw_store",
        parquet_dir=tmp_path / "parquet",
        reports_dir=tmp_path / "reports",
        source_kind=SourceKind.REAL,
    )
    assert "skipped_idempotent" in summary2["daily_sales_inventory.parquet"]


def test_real_runner_matches_local_scorer_and_backtest_report_exists() -> None:
    """Runner parses official evaluate.py identically to local_scorer on dev predictions."""
    repo_root = Path(__file__).resolve().parents[2]
    data_dir = resolve_r1_data_dir()
    eval_py = repo_root / "data" / "raw" / "evaluate.py"
    dev_truth = data_dir / "dev_truth.csv"
    dev_sub = repo_root / "reports" / "R1_predictions_dev.csv"
    if not dev_sub.is_file():
        run_submit(
            data_dir=data_dir,
            dev_output_path=dev_sub,
            raw_root=repo_root / "data" / "raw",
            run_official_eval=False,
        )

    rep = run_official_evaluate(
        submission_path=dev_sub,
        truth_path=dev_truth,
        evaluate_script=eval_py,
    )
    loc = evaluate_csv_files(
        submission_path_str=str(dev_sub),
        truth_path_str=str(dev_truth),
        source_label="real",
    )
    assert rep.primary_score == round(loc.precision_at_k, 6)
    assert rep.row_recall == round(loc.recall, 6)
    assert rep.n_store_days_missing == 0

    bt_reports = sorted((repo_root / "reports").glob("backtest_*.json"))
    if bt_reports:
        data = json.loads(bt_reports[-1].read_text(encoding="utf-8"))
        assert data["metadata"]["dataset_name"] == OFFICIAL_DATASET_NAME
        assert data["metadata"]["holdout_read_count"] >= 1


def test_real_learned_ranker_validation_report_and_dev_parity() -> None:
    """Prompt 9B validation report & trained model exist locally with >=90% pool recall."""
    repo_root = Path(__file__).resolve().parents[2]
    val_json = repo_root / "reports" / "learned_ranker_validation.json"
    model_json = repo_root / "models" / "learned_ranker.json"
    assert val_json.is_file(), f"Missing {val_json}; run make train first"
    assert model_json.is_file(), f"Missing {model_json}; run make train first"

    rep = json.loads(val_json.read_text(encoding="utf-8"))
    assert rep["dataset_name"] == OFFICIAL_DATASET_NAME
    assert rep["pool_positive_recall"] >= 0.90
    assert rep["learned_heldout"]["precision_at_20"] >= rep["rules_heldout"]["precision_at_20"]


def test_real_impact_report_and_json_match_pack_measurements() -> None:
    """`reports/impact.json` and `docs/IMPACT.md` reflect real R1 dev measurements & tags."""
    repo_root = Path(__file__).resolve().parents[2]
    impact_json = repo_root / "reports" / "impact.json"
    impact_md = repo_root / "docs" / "IMPACT.md"
    assert impact_json.is_file(), f"Missing {impact_json}; run make impact first"
    assert impact_md.is_file(), f"Missing {impact_md}; run make impact first"

    payload = json.loads(impact_json.read_text(encoding="utf-8"))
    assert payload["dataset_name"] == OFFICIAL_DATASET_NAME
    assert payload["dev_stores_summary"]["n_stores"] == 13
    assert payload["chain_scaled_summary"]["n_stores"] == 25
    assert payload["chain_scaled_summary"]["uses_store_similarity_assumption"] is True
    tags = {row["name"]: row["tag"] for row in payload["tagged_inputs"]}
    assert tags["precision_at_20"] == "DATA"
    assert tags["recovery_rate"] == "ASSUMPTION"
    assert payload["chain_monte_carlo"]["net_p5_inr"] <= payload["chain_monte_carlo"]["net_p95_inr"]
