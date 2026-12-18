"""Unit tests for leakage-free backtest runner, splits, holdout guard, CIs, and sample CLI."""

from __future__ import annotations

import csv
import json
from datetime import date
from pathlib import Path

import pytest
from cli.backtest import SAMPLE_DATASET_NAME, run_backtest_cli
from engine.config import EngineConfig
from engine.evaluation.local_scorer import evaluate_csv_files
from engine.evaluation.runner import run_official_evaluate
from engine.evaluation.splits import (
    HoldoutAccessTracker,
    HoldoutGuardError,
    build_rolling_weekly_folds,
    build_stratified_store_folds,
    cluster_bootstrap_ci,
)
from engine.optimise import OptimiseCandidate, rank_candidates


def test_runner_parses_subprocess_and_matches_local_scorer(tmp_path: Path) -> None:
    """Runner invokes subprocess evaluator cleanly and matches `local_scorer.py` primary score."""
    sub_csv = tmp_path / "sub.csv"
    truth_csv = tmp_path / "truth.csv"
    eval_py = tmp_path / "mock_evaluate.py"
    out_json = tmp_path / "score.json"

    with sub_csv.open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["date", "store_id", "sku_id", "rank", "confidence", "reason", "predicted_type"])
        w.writerow(["2026-06-04", "STR-1", "SKU-1", "1", "0.95", "Silent 5d", "phantom"])
        w.writerow(["2026-06-04", "STR-1", "SKU-2", "2", "0.80", "Silent 4d", "delisted"])

    with truth_csv.open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["date", "store_id", "sku_id", "label_type", "episode_id"])
        w.writerow(["2026-06-04", "STR-1", "SKU-1", "phantom", "EP-1"])
        w.writerow(["2026-06-04", "STR-1", "SKU-2", "delisted", "EP-2"])

    eval_py.write_text(
        "\n".join(
            [
                "import argparse, json, sys",
                "from pathlib import Path",
                "sys.path.insert(0, r'" + str(Path(__file__).resolve().parents[2]) + "')",
                "from engine.evaluation.local_scorer import evaluate_csv_files",
                "ap = argparse.ArgumentParser()",
                "ap.add_argument('--submission', required=True)",
                "ap.add_argument('--truth', required=True)",
                "ap.add_argument('--out', required=True)",
                "a = ap.parse_args()",
                "r = evaluate_csv_files(submission_path_str=a.submission, truth_path_str=a.truth)",
                "payload = {",
                "  'primary_score': round(r.precision_at_k, 6),",
                "  'ceiling_precision_at_20': round(r.ceiling_precision_at_k, 6),",
                "  'row_recall': round(r.recall, 6),",
                "  'episode_recall': round(r.episode_recall, 6),",
                "  'share_of_flags_on_delisted_decoys': round(r.share_of_flags_on_delisted, 6),",
                "  'n_store_days_scored': r.store_days_evaluated,",
                "  'n_dates': 1, 'n_stores': 1,",
                "  'n_store_days_missing': r.store_days_missing,",
                "  'n_hits': r.true_positives,",
                "  'n_positive_rows_in_truth': r.total_ground_truth_positives,",
                "  'n_positive_episodes_in_truth': r.total_positive_episodes,",
                "  'n_submitted_rows_scored': 2,",
                "  'n_submitted_rows_ignored_out_of_scope': 0,",
                "  'type_accuracy': r.type_accuracy,",
                "  'type_accuracy_n_rows': 2,",
                "}",
                "Path(a.out).write_text(json.dumps(payload), encoding='utf-8')",
                "print(f'Scored store-days : {r.store_days_evaluated} (1 dates x 1 stores)')",
                "print(f'PRIMARY  precision@20 : {r.precision_at_k:.4f}')",
                "print(f'  best possible (ceiling) : {r.ceiling_precision_at_k:.4f}')",
                "print(f'Row recall : {r.recall:.4f} ({r.true_positives} of 1 positive rows)')",
                "print(f'Episode recall : {r.episode_recall:.4f} (of 1 positive episodes)')",
                "print(f'Flags spent on delisted : {r.share_of_flags_on_delisted:.4f}')",
            ]
        ),
        encoding="utf-8",
    )

    rep = run_official_evaluate(
        submission_path=sub_csv,
        truth_path=truth_csv,
        evaluate_script=eval_py,
        out_json_path=out_json,
    )
    local_res = evaluate_csv_files(submission_path_str=str(sub_csv), truth_path_str=str(truth_csv))
    assert rep.primary_score == round(local_res.precision_at_k, 6) == 0.05
    assert rep.row_recall == round(local_res.recall, 6) == 1.0
    assert rep.share_of_flags_on_delisted == round(local_res.share_of_flags_on_delisted, 6) == 0.5
    assert out_json.is_file()


def test_time_folds_causal_and_holdout_guard_refuses_tuning() -> None:
    """Weekly folds strictly respect `train_end < eval_start` and refuse tuning on holdout."""
    cfg = EngineConfig()
    folds = build_rolling_weekly_folds(
        dev_start=date(2026, 6, 4),
        dev_end=date(2026, 9, 2),
        config=cfg,
        include_holdout=False,
    )
    assert len(folds) == 10
    holdout_start = date.fromisoformat(cfg.backtest_holdout_start)
    for f in folds:
        assert f.train_end < f.eval_start
        assert f.eval_end < holdout_start
        assert not f.is_holdout

    tracker = HoldoutAccessTracker(config=cfg)
    with pytest.raises(HoldoutGuardError):
        tracker.check_access([date(2026, 8, 13)], for_tuning=True, purpose="grid_search")
    assert tracker.read_count == 0

    assert tracker.check_access([date(2026, 8, 13), date(2026, 9, 2)], for_tuning=False)
    assert tracker.read_count == 1
    assert len(tracker.warnings_emitted) == 1


def test_store_folds_never_share_train_and_eval_stores() -> None:
    """Store-grouped folds stratify formats and guarantee disjoint train vs eval stores."""
    store_formats = {
        "STR-H1": "Hyper",
        "STR-H2": "Hyper",
        "STR-H3": "Hyper",
        "STR-H4": "Hyper",
        "STR-H5": "Hyper",
        "STR-M1": "Market",
        "STR-M2": "Market",
        "STR-M3": "Market",
        "STR-M4": "Market",
        "STR-E1": "Express",
        "STR-E2": "Express",
        "STR-E3": "Express",
        "STR-E4": "Express",
    }
    folds = build_stratified_store_folds(store_formats, n_folds=5)
    assert len(folds) == 5
    seen_eval: set[str] = set()
    for f in folds:
        tr_set = set(f.train_stores)
        ev_set = set(f.eval_stores)
        assert tr_set.isdisjoint(ev_set)
        assert tr_set | ev_set == set(store_formats.keys())
        seen_eval |= ev_set
    assert seen_eval == set(store_formats.keys())


def test_cluster_bootstrap_and_repeat_policy() -> None:
    """Cluster bootstrap returns valid reproducible bounds; product policy rotates clean SKUs."""
    scores = {
        (date(2026, 6, 4 + d), f"STR-{s}"): 0.1 + 0.05 * ((s + d) % 4)
        for s in range(5)
        for d in range(10)
    }
    ci1 = cluster_bootstrap_ci(scores, n_reps=100, seed=42)
    ci2 = cluster_bootstrap_ci(scores, n_reps=100, seed=42)
    assert ci1 == ci2
    assert ci1.ci_low <= ci1.mean <= ci1.ci_high

    cands = [
        OptimiseCandidate(sku_id="SKU-1", p_wrong_shelf=0.95, unclipped_log_odds=3.0),
        OptimiseCandidate(sku_id="SKU-2", p_wrong_shelf=0.80, unclipped_log_odds=1.4),
    ]
    off = rank_candidates(cands, config=EngineConfig(repeat_policy="official"))
    assert [c.sku_id for c in off.choices] == ["SKU-1", "SKU-2"]

    prod = rank_candidates(
        cands,
        suppressed_skus={"SKU-1"},
        config=EngineConfig(repeat_policy="product", recheck_days=7),
    )
    assert [c.sku_id for c in prod.choices] == ["SKU-2"]


def test_cli_backtest_on_synthetic_sample(tmp_path: Path) -> None:
    """Running backtest in CI sample mode emits `.md`/`.json` naming the synthetic dataset."""
    md_path, json_path, report = run_backtest_cli(
        split="both",
        use_sample=True,
        out_dir=tmp_path,
        write_docs=False,
        skip_ablations=True,
        config=EngineConfig(backtest_bootstrap_reps=25),
    )
    assert md_path.is_file()
    assert json_path.is_file()
    assert report["metadata"]["dataset_name"] == SAMPLE_DATASET_NAME
    assert len(report["metadata"]["obs_sha256"]) == 64
    assert len(report["baselines"]) >= 7
    assert len(report["store_folds"]) >= 2
    assert "per_format" in report["breakdowns"]
    assert "official" in report["list_behaviour"]
    assert "detectability_coverage" in report
    assert 0.0 <= float(report["detectability_coverage"]["coverage_share"]) <= 1.0
    assert int(report["detectability_coverage"]["window_days"]) == 14
    md_text = md_path.read_text(encoding="utf-8")
    assert "Detectability & Blind-Spot Coverage" in md_text
    loaded = json.loads(json_path.read_text(encoding="utf-8"))
    assert loaded["metadata"]["dataset_name"] == SAMPLE_DATASET_NAME
