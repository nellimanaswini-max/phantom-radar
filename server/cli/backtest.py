"""Official leakage-free backtest CLI (`make backtest`, Prompt 9 T1-T7)."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import subprocess
import tempfile
import time
import tracemalloc
from collections.abc import Sequence
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

import duckdb
import numpy as np
import pandas as pd
from app.settings import resolve_r1_data_dir
from engine.config import EngineConfig
from engine.demand import ChainSignalAccumulator
from engine.detectability import (
    DetectabilityAssessment,
    assess_store_detectability,
    summarize_detectability_coverage,
)
from engine.evaluation.backtest import (
    MetricWithCI,
    compute_breakdowns,
    evaluate_store_grouped_folds,
    evaluate_time_splits,
    measure_list_behaviour,
    run_layer_ablations,
    run_official_baseline_cli,
    run_simple_baseline_rules,
    simulate_product_repeat_policy,
    summarize_predictions_with_ci,
)
from engine.evaluation.runner import OfficialEvalReport, run_official_evaluate
from engine.evaluation.splits import HoldoutAccessTracker
from engine.pipeline import EngineCandidate, run_store_pipeline
from engine.systemic import (
    SystemicSignalAccumulator,
    collect_store_morning_systemic_inputs,
)
from numpy.typing import NDArray

from cli._r1_io import (
    load_master_metadata as _load_master_metadata,
)
from cli._r1_io import (
    load_sku_margins as _load_sku_margins,
)
from cli._r1_io import (
    load_store_arrays as _load_store_arrays,
)

OFFICIAL_DATASET_NAME = "R1 official synthetic pack, dev labels"
SAMPLE_DATASET_NAME = "synthetic CI sample (data/samples)"


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _git_short_commit(repo_root: Path) -> str:
    try:
        proc = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"],  # noqa: S607
            cwd=str(repo_root),
            capture_output=True,
            text=True,
            check=False,
        )
        val = proc.stdout.strip()
        return val if proc.returncode == 0 and val else "nogit"
    except OSError:
        return "nogit"


def _load_store_regions(data_dir: Path, *, use_sample: bool) -> dict[str, str]:
    regions: dict[str, str] = {}
    store_file = data_dir / ("stores_sample.csv" if use_sample else "store_master.csv")
    if store_file.is_file():
        with store_file.open("r", encoding="utf-8", newline="") as handle:
            for row in csv.DictReader(handle):
                sid = str(row.get("store_id", "")).strip()
                reg = str(row.get("region") or "").strip()
                if sid and reg:
                    regions[sid] = reg
    return regions


def _cands_to_df(cands: Sequence[EngineCandidate]) -> pd.DataFrame:
    if not cands:
        return pd.DataFrame(
            columns=[
                "date",
                "store_id",
                "sku_id",
                "rank",
                "confidence",
                "reason",
                "predicted_type",
            ]
        )
    return pd.DataFrame(
        [
            {
                "date": c.candidate_date.isoformat(),
                "store_id": c.store_id,
                "sku_id": c.sku_id,
                "rank": int(c.rank),
                "confidence": round(min(1.0, max(0.0, float(c.score))), 4),
                "reason": c.reason,
                "predicted_type": c.predicted_type,
            }
            for c in cands
        ]
    )


def _compute_causal_row_features(
    *,
    dev_stores: Sequence[str],
    dates: Sequence[date],
    sku_ids: Sequence[str],
    store_data: dict[
        str,
        tuple[
            NDArray[np.float64],
            NDArray[np.float64],
            NDArray[np.bool_],
            NDArray[np.bool_],
        ],
    ],
    emit_dates: frozenset[date],
    target_keys_by_store_date: dict[tuple[str, str], set[str]],
) -> pd.DataFrame:
    """Extract causal (< D) pre-run rate & flat-stock days for volume/frozen-stock breakdowns."""
    date_to_idx = {d: i for i, d in enumerate(dates)}
    sku_to_idx = {s: i for i, s in enumerate(sku_ids)}
    rows: list[dict[str, Any]] = []
    for sid in dev_stores:
        u, oh, _op, rec = store_data[sid]
        n_skus, n_days = u.shape
        sales = np.where(rec & np.isfinite(u), np.maximum(0.0, u), 0.0)
        cs_sales = np.hstack([np.zeros((n_skus, 1)), np.cumsum(sales, axis=1)])
        cs_cnt = np.hstack(
            [np.zeros((n_skus, 1), dtype=np.int64), np.cumsum(rec.astype(np.int64), axis=1)]
        )

        # Track consecutive flat positive on-hand days causally
        frozen_hist = np.zeros((n_skus, n_days), dtype=np.int64)
        frozen = np.zeros(n_skus, dtype=np.int64)
        prev_oh = np.full(n_skus, np.nan)
        has_prev = np.zeros(n_skus, dtype=bool)
        for t in range(n_days):
            oh_t = oh[:, t]
            v_t = rec[:, t] & np.isfinite(oh_t)
            unch = v_t & has_prev & (oh_t == prev_oh) & (oh_t > 0.0)
            chg = v_t & (~unch)
            frozen = np.where(unch, frozen + 1, np.where(chg, np.where(oh_t > 0.0, 1, 0), frozen))
            has_prev = has_prev | v_t
            prev_oh = np.where(v_t, oh_t, prev_oh)
            frozen_hist[:, t] = frozen

        for d in sorted(emit_dates):
            d_idx = date_to_idx.get(d, -1)
            hist_end = d_idx - 1
            if hist_end < 0:
                continue
            d_iso = d.isoformat()
            wanted = target_keys_by_store_date.get((d_iso, sid))
            if not wanted:
                continue
            lo = max(0, d_idx - 28)
            cnt = np.maximum(1, cs_cnt[:, d_idx] - cs_cnt[:, lo])
            rate = (cs_sales[:, d_idx] - cs_sales[:, lo]) / cnt
            f_col = frozen_hist[:, hist_end]
            for kid in wanted:
                k = sku_to_idx.get(kid)
                if k is None:
                    continue
                rows.append(
                    {
                        "date": d_iso,
                        "store_id": sid,
                        "sku_id": kid,
                        "pre_rate": float(rate[k]),
                        "frozen_days": int(f_col[k]),
                    }
                )
    return pd.DataFrame(rows)


def _format_ci(p20: float, lo: float, hi: float) -> str:
    return f"{p20:.4f} [{lo:.4f}, {hi:.4f}]"


def _render_list_behaviour_md(
    *,
    dataset_name: str,
    dataset_sha256: str,
    official_metric: MetricWithCI,
    official_behav: dict[str, Any],
    product_metric: MetricWithCI,
    product_behav: dict[str, Any],
    recheck_days: int,
) -> str:
    off_ci = _format_ci(
        official_metric.precision_at_20,
        official_metric.ci_low,
        official_metric.ci_high,
    )
    prod_ci = _format_ci(
        product_metric.precision_at_20,
        product_metric.ci_low,
        product_metric.ci_high,
    )
    off_streak = (
        f"{official_behav['median_consecutive_days_listed']:.1f} / "
        f"{official_behav['p75_consecutive_days_listed']:.1f} / "
        f"{official_behav['p90_consecutive_days_listed']:.1f}"
    )
    prod_streak = (
        f"{product_behav['median_consecutive_days_listed']:.1f} / "
        f"{product_behav['p75_consecutive_days_listed']:.1f} / "
        f"{product_behav['p90_consecutive_days_listed']:.1f}"
    )
    off_hits_split = (
        f"{official_behav['share_of_hits_repeat']:.4f} vs "
        f"{official_behav['share_of_hits_new_episode']:.4f}"
    )
    prod_hits_split = (
        f"{product_behav['share_of_hits_repeat']:.4f} vs "
        f"{product_behav['share_of_hits_new_episode']:.4f}"
    )
    off_ft = (
        f"{official_behav['first_time_hit_rate']:.4f} "
        f"({official_behav['first_time_hit_count']}/{official_behav['first_time_flag_count']})"
    )
    prod_ft = (
        f"{product_behav['first_time_hit_rate']:.4f} "
        f"({product_behav['first_time_hit_count']}/{product_behav['first_time_flag_count']})"
    )
    off_rep = (
        f"{official_behav['repeat_hit_rate']:.4f} "
        f"({official_behav['repeat_hit_count']}/{official_behav['repeat_flag_count']})"
    )
    prod_rep = (
        f"{product_behav['repeat_hit_rate']:.4f} "
        f"({product_behav['repeat_hit_count']}/{product_behav['repeat_flag_count']})"
    )

    lines = [
        "# List Behaviour & Manager Usability Report",
        "",
        f"- **Dataset:** `{dataset_name}` (`sha256:{dataset_sha256[:12]}`)",
        "- **Window:** Dev `2026-06-04..2026-09-02` (13 `dev_labelled` stores, 1,183 store-days)",
        "- **Official vs Product Policy (`RULES.md` §E31 / Prompt 9 T6):**",
        "  - `repeat_policy: official` keeps persistent unfixed shelves listed so `evaluate.py`",
        "    (`hits / 20`, non-reactive truth labels) scores full episode persistence.",
        f"  - `repeat_policy: product` (`recheck_days={recheck_days}`) rotates shelves marked",
        "    clean by a store manager out of the daily top-20 for `recheck_days` days.",
        "",
        "## Official vs Product Policy Comparison",
        "",
        f"| Metric | `official` (export) | `product` (`recheck={recheck_days}d`) |",
        "|---|---:|---:|",
        f"| Mean `precision@20` [95% cluster CI] | {off_ci} | {prod_ci} |",
        f"| Row recall | {official_metric.row_recall:.4f} | {product_metric.row_recall:.4f} |",
        (
            f"| Episode recall | {official_metric.episode_recall:.4f} | "
            f"{product_metric.episode_recall:.4f} |"
        ),
        (
            f"| Flags spent on `delisted` | {official_metric.share_of_flags_on_delisted:.4f} | "
            f"{product_metric.share_of_flags_on_delisted:.4f} |"
        ),
        (
            "| Yesterday-to-today overlap share | "
            f"{official_behav['mean_yesterday_overlap_share']:.4f} | "
            f"{product_behav['mean_yesterday_overlap_share']:.4f} |"
        ),
        f"| Consecutive days listed (med / p75 / p90) | {off_streak} | {prod_streak} |",
        (
            "| Distinct shelves checked / store / week | "
            f"{official_behav['distinct_shelves_per_store_week']:.2f} | "
            f"{product_behav['distinct_shelves_per_store_week']:.2f} |"
        ),
        f"| Share of hits repeat vs new episode | {off_hits_split} | {prod_hits_split} |",
        f"| First-time flag hit rate | {off_ft} | {prod_ft} |",
        f"| Repeat flag hit rate | {off_rep} | {prod_rep} |",
        "",
        "## Interpretation",
        "",
        "- Under `official` mode, persistent phantom shelves stay ranked while unfixed (yielding",
        (
            f"  `{official_behav['repeat_hit_rate']:.4f}` hit rate on repeats and "
            f"`{official_behav['median_consecutive_days_listed']:.1f}`"
        ),
        "  median consecutive days listed).",
        f"- Under `product` mode (`recheck_days={recheck_days}`), rotating verified-clean shelves",
        "  cuts repeated checks of false alarms and increases unique shelf coverage per week.",
    ]
    return "\n".join(lines) + "\n"


def _render_backtest_markdown(report: dict[str, Any]) -> str:
    meta = report["metadata"]
    lines = [
        "# Phantom Radar Backtest Report",
        "",
        f"- **Dataset:** {meta['dataset_name']}",
        f"- **Observations SHA-256:** `{meta['obs_sha256']}`",
        f"- **Truth SHA-256:** `{meta['truth_sha256']}`",
        f"- **Git Commit:** `{meta['commit']}`",
        f"- **Generated At (UTC):** `{meta['generated_at_utc']}`",
        f"- **Split Mode:** `{meta['split_mode']}` | **Seed:** `{meta['seed']}`",
        (
            f"- **Runtime:** `{meta['elapsed_sec']:.2f}s` | "
            f"**Peak Python Traced Memory:** `{meta['peak_memory_mb']:.2f} MB`"
        ),
        (
            f"- **Holdout Reads in Run:** `{meta['holdout_read_count']}` "
            f"(`{meta['holdout_window']}` — evaluation only; tuning strictly refused)"
        ),
        "",
    ]
    if meta.get("official_eval_verified") is not None:
        oe = meta["official_eval_verified"]
        lines.extend(
            [
                "## Official `evaluate.py` Headline Verification",
                "",
                (
                    f"- **PRIMARY precision@20:** `{oe['primary_score']:.4f}` "
                    f"(ceiling `{oe['ceiling_precision_at_20']:.4f}`, "
                    f"missing store-days `{oe['n_store_days_missing']}`)"
                ),
                (
                    f"- **Row recall:** `{oe['row_recall']:.4f}` | "
                    f"**Episode recall:** `{oe['episode_recall']:.4f}` | "
                    f"**Delisted flag share:** `{oe['share_of_flags_on_delisted']:.4f}`"
                ),
                "",
            ]
        )

    lines.extend(
        [
            "## Baselines Comparison (Identical As-Of Data & Scorer, 95% Cluster Bootstrap CI)",
            "",
            "| Model / Rule | `precision@20` [95% CI] | Row Recall | "
            "Episode Recall | Delisted Share | Store-Days |",
            "|---|---:|---:|---:|---:|---:|",
        ]
    )
    for b in report["baselines"]:
        ci_s = _format_ci(b["precision_at_20"], b["ci_low"], b["ci_high"])
        lines.append(
            f"| {b['name']} | {ci_s} | {b['row_recall']:.4f} | "
            f"{b['episode_recall']:.4f} | {b['share_of_flags_on_delisted']:.4f} | "
            f"{b['n_store_days']} |"
        )

    if report.get("time_folds"):
        lines.extend(
            [
                "",
                "## Time Splits (Rolling Weekly Tuning Folds `< 2026-08-13` + Reserved Holdout)",
                "",
                "| Fold | Train End | Eval Window | `precision@20` [95% CI] | "
                "Row Recall | Delisted Share |",
                "|---|---|---|---|---:|---:|",
            ]
        )
        for wf in report["time_folds"]:
            w_ci = _format_ci(wf["precision_at_20"], wf["ci_low"], wf["ci_high"])
            lines.append(
                f"| Week {wf['fold_id']} | {wf['train_end']} | "
                f"{wf['eval_start']}..{wf['eval_end']} | {w_ci} | "
                f"{wf['row_recall']:.4f} | {wf['delisted_share']:.4f} |"
            )
        if report.get("holdout"):
            h = report["holdout"]
            h_ci = _format_ci(h["precision_at_20"], h["ci_low"], h["ci_high"])
            h_win = f"{h['extra']['holdout_start']}..{h['extra']['holdout_end']}"
            lines.append(
                f"| **Holdout (read once)** | 2026-08-12 | {h_win} | **{h_ci}** | "
                f"**{h['row_recall']:.4f}** | **{h['share_of_flags_on_delisted']:.4f}** |"
            )

    if report.get("store_folds"):
        pooled = report["store_folds_pooled"]
        p_ci = _format_ci(pooled["precision_at_20"], pooled["ci_low"], pooled["ci_high"])
        lines.extend(
            [
                "",
                "## Store-Grouped 5-Fold CV (Format-Stratified, Train-Only Peers)",
                "",
                (
                    f"**Pooled Out-of-Store `precision@20`:** `{p_ci}` "
                    f"(row recall `{pooled['row_recall']:.4f}`, "
                    f"episode recall `{pooled['episode_recall']:.4f}`, "
                    f"delisted `{pooled['share_of_flags_on_delisted']:.4f}`)"
                ),
                "",
                "| Fold | Eval Stores | Format Counts | `precision@20` [95% CI] | "
                "Row Recall | Episode Recall | Delisted Share |",
                "|---|---|---|---:|---:|---:|---:|",
            ]
        )
        for sf in report["store_folds"]:
            s_ci = _format_ci(sf["precision_at_20"], sf["ci_low"], sf["ci_high"])
            ev_str = ", ".join(sf["eval_stores"])
            lines.append(
                f"| Fold {sf['fold_id']} | {ev_str} | {sf['eval_format_counts']} | "
                f"{s_ci} | {sf['row_recall']:.4f} | {sf['episode_recall']:.4f} | "
                f"{sf['delisted_share']:.4f} |"
            )

    bd = report["breakdowns"]
    lines.extend(
        [
            "",
            "## Breakdowns (Current Engine)",
            "",
            "### Per Store Format",
            "",
            "| Format | Stores | `precision@20` [95% CI] | Row Recall | "
            "Episode Recall | Delisted Share |",
            "|---|---:|---:|---:|---:|---:|",
        ]
    )
    for r in bd["per_format"]:
        r_ci = _format_ci(r["precision_at_20"], r["ci_low"], r["ci_high"])
        lines.append(
            f"| {r['format']} | {r['n_stores']} | {r_ci} | {r['row_recall']:.4f} | "
            f"{r['episode_recall']:.4f} | {r['delisted_share']:.4f} |"
        )

    lines.extend(
        [
            "",
            "### Per Store",
            "",
            "| Store | Format | Region | `precision@20` [95% CI] | "
            "Row Recall | Ceiling | Delisted Share |",
            "|---|---|---|---:|---:|---:|---:|",
        ]
    )
    for r in bd["per_store"]:
        r_ci = _format_ci(r["precision_at_20"], r["ci_low"], r["ci_high"])
        lines.append(
            f"| {r['store_id']} | {r['format']} | {r['region']} | {r_ci} | "
            f"{r['row_recall']:.4f} | {r['ceiling']:.4f} | {r['delisted_share']:.4f} |"
        )

    lines.extend(
        [
            "",
            "### Per Label Type",
            "",
            "| Label Type | Truth Rows | Truth Episodes | Flagged Rows | "
            "Row Recall | Episode Recall | Flag Share |",
            "|---|---:|---:|---:|---:|---:|---:|",
        ]
    )
    for r in bd["per_label_type"]:
        lines.append(
            f"| {r['label_type']} | {r['truth_rows']} | {r['truth_episodes']} | "
            f"{r['flagged_rows']} | {r['row_recall']:.4f} | {r['episode_recall']:.4f} | "
            f"{r['share_of_total_flags']:.4f} |"
        )

    lines.extend(
        [
            "",
            "### Per Weekday & First Week of Month vs Rest",
            "",
            "| Slice | `precision@20` [95% CI] | Row Recall | Store-Days |",
            "|---|---:|---:|---:|",
        ]
    )
    for r in bd["per_weekday"]:
        r_ci = _format_ci(r["precision_at_20"], r["ci_low"], r["ci_high"])
        lines.append(f"| {r['weekday']} | {r_ci} | {r['row_recall']:.4f} | {r['n_store_days']} |")
    for r in bd["month_week1_vs_rest"]:
        r_ci = _format_ci(r["precision_at_20"], r["ci_low"], r["ci_high"])
        lines.append(
            f"| **{r['window']}** | {r_ci} | {r['row_recall']:.4f} | {r['n_store_days']} |"
        )

    if bd.get("volume_buckets"):
        lines.extend(
            [
                "",
                "### Volume & Frozen-Stock Buckets",
                "",
                "| Segment | Flagged Rows | Hits | Flag Hit Rate | Recall / Delisted Share |",
                "|---|---:|---:|---:|---:|",
            ]
        )
        for r in bd["volume_buckets"]:
            lines.append(
                f"| {r['bucket']} | {r['flagged_rows']} | {r['hits']} | "
                f"{r['flag_hit_rate']:.4f} | recall {r['recall_within_bucket']:.4f} |"
            )
        for r in bd["frozen_stock_buckets"]:
            lines.append(
                f"| {r['bucket']} | {r['flagged_rows']} | {r['hits']} | "
                f"{r['flag_hit_rate']:.4f} | delisted {r['delisted_share']:.4f} |"
            )

    if report.get("ablations"):
        lines.extend(
            [
                "",
                "## Per-Layer Ablations",
                "",
                "| Variant | `precision@20` [95% CI] | Delta vs Full | "
                "Row Recall | Episode Recall | Delisted Share |",
                "|---|---:|---:|---:|---:|---:|",
            ]
        )
        for a in report["ablations"]:
            a_ci = _format_ci(a["precision_at_20"], a["ci_low"], a["ci_high"])
            lines.append(
                f"| {a['variant']} | {a_ci} | {a['delta_vs_full']:+.4f} | "
                f"{a['row_recall']:.4f} | {a['episode_recall']:.4f} | "
                f"{a['delisted_share']:.4f} |"
            )

    lb = report["list_behaviour"]
    prod_m = lb["product_metric"]
    prod_ci = _format_ci(prod_m["precision_at_20"], prod_m["ci_low"], prod_m["ci_high"])
    lines.extend(
        [
            "",
            "## List Behaviour (`official` vs `product`)",
            "",
            (
                "- `official` repeat overlap: "
                f"`{lb['official']['mean_yesterday_overlap_share']:.4f}`, "
                f"median streak `{lb['official']['median_consecutive_days_listed']:.1f}` days, "
                f"`{lb['official']['distinct_shelves_per_store_week']:.2f}` shelves/store/week"
            ),
            (
                f"- `product` (`recheck_days={lb['recheck_days']}`) repeat overlap: "
                f"`{lb['product']['mean_yesterday_overlap_share']:.4f}`, "
                f"median streak `{lb['product']['median_consecutive_days_listed']:.1f}` days, "
                f"`{lb['product']['distinct_shelves_per_store_week']:.2f}` shelves/store/week, "
                f"`precision@20` `{prod_ci}`"
            ),
        ]
    )
    det_cov = report.get("detectability_coverage")
    if isinstance(det_cov, dict):
        win = int(det_cov.get("window_days", 14))
        lines.extend(
            [
                "",
                f"## Detectability & Blind-Spot Coverage ({win}-Day Window)",
                "",
                f"- **Coverage statement:** {det_cov.get('statement', '')}",
                (
                    f"- **Detectable within {win} days:** "
                    f"`{det_cov.get('detectable_within_window', 0)}/"
                    f"{det_cov.get('total_pairs', 0)}` "
                    f"(`{float(det_cov.get('coverage_share', 0.0)):.4f}`)"
                ),
                (
                    f"- **Blind-spot SKU-store pairs:** "
                    f"`{det_cov.get('blind_spot_count', 0)}` "
                    f"(`{float(det_cov.get('blind_spot_share', 0.0)):.4f}`)"
                ),
                (
                    "- **Median days-to-detect (detectable pairs):** "
                    f"`{det_cov.get('median_days_to_detect')}`"
                ),
            ]
        )
    return "\n".join(lines) + "\n"


def _append_evidence(
    *,
    evidence_path: Path,
    command_str: str,
    report: dict[str, Any],
    md_report_path: Path,
    json_report_path: Path,
) -> None:
    meta = report["metadata"]
    cur = next(b for b in report["baselines"] if b["name"].startswith("Current Phantom Radar"))
    base = next(
        (b for b in report["baselines"] if "N=7" in b["name"]),
        report["baselines"][0],
    )
    pooled = report.get("store_folds_pooled")
    hold = report.get("holdout")
    cur_ci = _format_ci(cur["precision_at_20"], cur["ci_low"], cur["ci_high"])
    base_ci = _format_ci(base["precision_at_20"], base["ci_low"], base["ci_high"])
    block_lines = [
        "",
        f"## Backtest Run — {meta['generated_at_utc']} (`{meta['commit']}`)",
        "",
        (
            f"- **Dataset:** `{meta['dataset_name']}` "
            f"(`sha256:{meta['obs_sha256'][:12]}`, truth `sha256:{meta['truth_sha256'][:12]}`)"
        ),
        f"- **Command:** `{command_str}`",
        f"- **Reports:** `{md_report_path.name}`, `{json_report_path.name}`",
        (
            f"- **Current Engine Dev `precision@20` [95% cluster CI]:** `{cur_ci}` "
            f"(row recall `{cur['row_recall']:.4f}`, episode recall `{cur['episode_recall']:.4f}`, "
            f"delisted `{cur['share_of_flags_on_delisted']:.4f}`)"
        ),
        (
            f"- **Official Baseline (`N=7`) `precision@20` [95% CI]:** `{base_ci}` "
            f"(delisted `{base['share_of_flags_on_delisted']:.4f}`)"
        ),
    ]
    if hold is not None:
        hold_ci = _format_ci(hold["precision_at_20"], hold["ci_low"], hold["ci_high"])
        block_lines.append(
            f"- **Holdout (`2026-08-13..2026-09-02`, read #{meta['holdout_read_count']}):** "
            f"`{hold_ci}` (delisted `{hold['share_of_flags_on_delisted']:.4f}`)"
        )
    if pooled is not None:
        p_ci = _format_ci(pooled["precision_at_20"], pooled["ci_low"], pooled["ci_high"])
        block_lines.append(f"- **Store-Grouped 5-Fold Pooled OOS `precision@20`:** `{p_ci}`")
    block = "\n".join(block_lines) + "\n"

    if not evidence_path.is_file():
        header = (
            "# Phantom Radar — Empirical Evidence Log\n\n"
            "Every metric reported in this repository is traced directly to a "
            "reproducible command and dataset fingerprint.\n"
        )
        evidence_path.write_text(header + block, encoding="utf-8")
    else:
        existing = evidence_path.read_text(encoding="utf-8")
        evidence_path.write_text(existing.rstrip() + "\n" + block, encoding="utf-8")


def run_backtest_cli(
    *,
    split: str = "both",
    use_sample: bool = False,
    data_dir: Path | None = None,
    out_dir: Path | None = None,
    write_docs: bool | None = None,
    skip_ablations: bool = False,
    config: EngineConfig | None = None,
) -> tuple[Path, Path, dict[str, Any]]:
    """Execute full leakage-free backtest and return `(md_path, json_path, report_dict)`."""
    t_start = time.perf_counter()
    tracemalloc.start()

    repo_root = Path(__file__).resolve().parents[2]
    cfg_base = config if config is not None else EngineConfig()
    cfg = replace(
        cfg_base,
        official_slot_fill=True,
        use_target_day_promo=False,
    )

    resolved_data = (
        data_dir
        if data_dir is not None
        else ((repo_root / "data" / "samples") if use_sample else resolve_r1_data_dir())
    )
    resolved_out = out_dir if out_dir is not None else (repo_root / "reports")
    resolved_out.mkdir(parents=True, exist_ok=True)
    should_write_docs = (not use_sample) if write_docs is None else write_docs

    obs_path = (
        resolved_data / "observations_sample.csv"
        if use_sample
        else resolved_data / "daily_sales_inventory.parquet"
    )
    truth_path = (
        resolved_data / "truth_sample.csv" if use_sample else resolved_data / "dev_truth.csv"
    )
    if not obs_path.is_file():
        raise FileNotFoundError(f"Missing observation dataset: {obs_path}")
    if not truth_path.is_file():
        raise FileNotFoundError(f"Missing truth file: {truth_path}")

    obs_sha = _sha256_file(obs_path)
    truth_sha = _sha256_file(truth_path)
    dataset_name = SAMPLE_DATASET_NAME if use_sample else OFFICIAL_DATASET_NAME
    commit_sha = _git_short_commit(repo_root)

    truth_df = pd.read_csv(truth_path, dtype=str, keep_default_na=False)
    truth_df["date"] = pd.to_datetime(truth_df["date"]).dt.strftime("%Y-%m-%d")
    dev_stores = sorted(truth_df["store_id"].unique().tolist())

    store_formats, sku_categories = _load_master_metadata(resolved_data, use_sample=use_sample)
    store_regions = _load_store_regions(resolved_data, use_sample=use_sample)
    sku_margins = _load_sku_margins(resolved_data, use_sample=use_sample)

    con = duckdb.connect(":memory:")
    try:
        rel = (
            con.read_csv(str(obs_path), header=True)
            if use_sample
            else con.read_parquet(str(obs_path))
        )
        rel.create_view("obs_raw")
        has_on_hand_eod = "on_hand_eod" in rel.columns
        all_stores = [
            str(r[0])
            for r in con.execute(
                "SELECT DISTINCT store_id FROM obs_raw ORDER BY store_id"
            ).fetchall()
        ]
        obs_dates: list[date] = [
            r[0]
            for r in con.execute(
                "SELECT DISTINCT CAST(date AS DATE) AS d FROM obs_raw ORDER BY d"
            ).fetchall()
        ]
        sku_ids = [
            str(r[0])
            for r in con.execute("SELECT DISTINCT sku_id FROM obs_raw ORDER BY sku_id").fetchall()
        ]
        obs_date_set = set(obs_dates)
        full_dates = list(obs_dates)
        dates_d64 = np.array([d.isoformat() for d in full_dates], dtype="datetime64[D]")
        skus_arr = np.array(sku_ids, dtype=str)

        dev_start = (
            min(date.fromisoformat(d) for d in truth_df["date"].unique())
            if use_sample
            else date.fromisoformat(cfg.official_dev_start)
        )
        dev_end = (
            max(date.fromisoformat(d) for d in truth_df["date"].unique())
            if use_sample
            else date.fromisoformat(cfg.official_dev_end)
        )
        emit_dates = frozenset(
            d
            for d in full_dates
            if dev_start <= d <= dev_end and (d - timedelta(days=1)) in obs_date_set
        )

        acc = ChainSignalAccumulator(dates=full_dates, sku_ids=sku_ids, config=cfg)
        store_data: dict[
            str,
            tuple[
                NDArray[np.float64],
                NDArray[np.float64],
                NDArray[np.bool_],
                NDArray[np.bool_],
            ],
        ] = {}
        for sid in all_stores:
            u, oh, op, rec = _load_store_arrays(
                con, sid, dates_d64, skus_arr, has_on_hand_eod=has_on_hand_eod
            )
            store_data[sid] = (u, oh, op, rec)
            acc.add_store(
                store_format=store_formats.get(sid, "Market"),
                units_sold=u,
                on_hand=oh,
                recorded=rec,
            )
        chain_signals = acc.build()
    finally:
        con.close()

    systemic_by_date = None
    if cfg.systemic_router_enabled and dev_stores:
        sys_acc = SystemicSignalAccumulator(dates=full_dates, sku_ids=sku_ids, config=cfg)
        for sid in dev_stores:
            u, oh, op, rec = store_data[sid]
            post_b, sil_b, oh_b, lost_b, elig_b = collect_store_morning_systemic_inputs(
                dates=full_dates,
                sku_ids=sku_ids,
                store_format=store_formats.get(sid, "Market"),
                units_sold=u,
                on_hand=oh,
                recorded=rec,
                on_promo=op,
                chain_signals=chain_signals,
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
        early_cutoff = min(emit_dates) if emit_dates else full_dates[-1]
        cal_sys = sys_acc.calibrate_thresholds_before(cutoff_date=early_cutoff)
        systemic_by_date = sys_acc.build(
            share_threshold=cal_sys.share_threshold,
            min_duration_days=cal_sys.min_duration_days,
        ).systemic_skus_by_date

    # 1. Run Current Phantom Radar across dev stores
    cur_cands: list[EngineCandidate] = []
    det_assessments: list[DetectabilityAssessment] = []
    for idx_s, sid in enumerate(dev_stores):
        u, oh, op, rec = store_data[sid]
        res = run_store_pipeline(
            store_id=sid,
            dates=full_dates,
            sku_ids=sku_ids,
            units_sold=u,
            on_hand=oh,
            recorded=rec,
            on_promo=op,
            store_format=store_formats.get(sid, "Market"),
            chain_signals=chain_signals,
            sku_categories=sku_categories if sku_categories else None,
            sku_margins=sku_margins if sku_margins else None,
            config=cfg,
            log_disabled_features=(idx_s == 0),
            official_slot_fill=True,
            emit_dates=emit_dates,
            systemic_skus_by_date=systemic_by_date,
        )
        cur_cands.extend(res.candidates)
        if full_dates and sku_ids:
            dem = res.demand_estimate
            det_assessments.extend(
                assess_store_detectability(
                    store_id=sid,
                    sku_ids=sku_ids,
                    expected_daily_demand=dem.expected_demand[:, -1],
                    dispersion=dem.dispersion[:, -1],
                    abstain=dem.abstain[:, -1],
                    config=cfg,
                )
            )
    detectability_cov = summarize_detectability_coverage(det_assessments, config=cfg)
    cur_df = _cands_to_df(cur_cands)
    cur_metric = summarize_predictions_with_ci(
        "Current Phantom Radar (Prompt 8)", cur_df, truth_df, config=cfg
    )

    # Official evaluate.py parity check when real pack is present
    eval_script = repo_root / "data" / "raw" / "evaluate.py"
    baseline_script = repo_root / "data" / "raw" / "baseline" / "baseline.py"
    off_report: OfficialEvalReport | None = None
    if not use_sample and eval_script.is_file():
        with tempfile.TemporaryDirectory() as tmp_eval:
            tmp_csv = Path(tmp_eval) / "cur_dev.csv"
            cur_df.to_csv(tmp_csv, index=False)
            off_report = run_official_evaluate(
                submission_path=tmp_csv,
                truth_path=truth_path,
                evaluate_script=eval_script,
            )

    # 2. Run Baselines under identical as-of data & scorer (T3)
    baselines: list[MetricWithCI] = []
    base_simple_data: dict[
        str, tuple[NDArray[np.float64], NDArray[np.float64], NDArray[np.bool_]]
    ] = {sid: (store_data[sid][0], store_data[sid][1], store_data[sid][3]) for sid in dev_stores}
    if not use_sample and baseline_script.is_file():
        with tempfile.TemporaryDirectory() as tmp_b:
            for n_val in (7, 3, 5, 10, 14):
                sub_csv = run_official_baseline_cli(
                    baseline_script=baseline_script,
                    raw_data_dir=resolved_data,
                    n_min_run=n_val,
                    out_dir=Path(tmp_b) / f"n_{n_val}",
                )
                b_df = pd.read_csv(sub_csv, dtype=str, keep_default_na=False)
                b_df["rank"] = b_df["rank"].astype(int)
                b_df["confidence"] = b_df["confidence"].astype(float)
                label = (
                    "Official baseline.py (N=7)"
                    if n_val == 7
                    else f"Official baseline.py (N={n_val})"
                )
                baselines.append(summarize_predictions_with_ci(label, b_df, truth_df, config=cfg))
    else:
        for n_val in (7, 3, 5, 10, 14):
            b_df = run_simple_baseline_rules(
                store_ids=dev_stores,
                dates=full_dates,
                sku_ids=sku_ids,
                store_data=base_simple_data,
                emit_dates=emit_dates,
                rule="baseline_n",
                n_min_run=n_val,
            )
            baselines.append(
                summarize_predictions_with_ci(
                    f"Baseline rule (N={n_val})", b_df, truth_df, config=cfg
                )
            )

    for rule_key, rule_label in [
        ("longest_silence", "Heuristic: Longest silence (on_hand > 0)"),
        ("rate_x_silence", "Heuristic: rate x silence (N >= 1)"),
    ]:
        h_df = run_simple_baseline_rules(
            store_ids=dev_stores,
            dates=full_dates,
            sku_ids=sku_ids,
            store_data=base_simple_data,
            emit_dates=emit_dates,
            rule=rule_key,
        )
        baselines.append(summarize_predictions_with_ci(rule_label, h_df, truth_df, config=cfg))
    baselines.append(cur_metric)

    # 3. Splits: time & store-grouped (T2) with HoldoutAccessTracker
    holdout_tracker = HoldoutAccessTracker(config=cfg)
    time_folds: list[dict[str, Any]] = []
    holdout_m: MetricWithCI | None = None
    if split in ("time", "both"):
        time_folds, holdout_m = evaluate_time_splits(
            preds_df=cur_df,
            truth_df=truth_df,
            dev_start=dev_start,
            dev_end=dev_end,
            holdout_tracker=holdout_tracker,
            config=cfg,
            official_evaluate_script=eval_script if not use_sample else None,
        )

    store_folds: list[dict[str, Any]] = []
    pooled_store_cv: MetricWithCI | None = None
    if split in ("store", "both"):
        dev_formats = {sid: store_formats.get(sid, "Market") for sid in dev_stores}
        store_folds, pooled_store_cv = evaluate_store_grouped_folds(
            dev_store_formats=dev_formats,
            dates=full_dates,
            sku_ids=sku_ids,
            store_data=store_data,
            sku_categories=sku_categories if sku_categories else None,
            sku_margins=sku_margins if sku_margins else None,
            emit_dates=emit_dates,
            truth_df=truth_df,
            config=cfg,
        )

    # 4. Breakdowns & Per-layer ablations (T4)
    target_keys_sd: dict[tuple[str, str], set[str]] = {}
    for src_df in (cur_df, truth_df):
        if not src_df.empty:
            for d_s, st_s, sk_s in zip(
                src_df["date"], src_df["store_id"], src_df["sku_id"], strict=True
            ):
                target_keys_sd.setdefault((str(d_s), str(st_s)), set()).add(str(sk_s))
    causal_feats_df = _compute_causal_row_features(
        dev_stores=dev_stores,
        dates=full_dates,
        sku_ids=sku_ids,
        store_data=store_data,
        emit_dates=emit_dates,
        target_keys_by_store_date=target_keys_sd,
    )
    breakdowns = compute_breakdowns(
        preds_df=cur_df,
        truth_df=truth_df,
        store_formats=store_formats,
        store_regions=store_regions,
        sku_metadata_df=causal_feats_df,
        config=cfg,
    )
    ablations = (
        []
        if skip_ablations
        else run_layer_ablations(
            dev_stores=dev_stores,
            dates=full_dates,
            sku_ids=sku_ids,
            store_data=store_data,
            store_formats=store_formats,
            chain_signals=chain_signals,
            sku_categories=sku_categories if sku_categories else None,
            sku_margins=sku_margins if sku_margins else None,
            emit_dates=emit_dates,
            truth_df=truth_df,
            base_config=cfg,
            full_metric=cur_metric,
        )
    )

    # 5. List behaviour: official vs product (T6)
    official_behav = measure_list_behaviour(cur_df, truth_df)
    product_metric, product_behav = simulate_product_repeat_policy(
        dev_stores=dev_stores,
        dates=full_dates,
        sku_ids=sku_ids,
        store_data=store_data,
        store_formats=store_formats,
        chain_signals=chain_signals,
        sku_categories=sku_categories if sku_categories else None,
        sku_margins=sku_margins if sku_margins else None,
        emit_dates=emit_dates,
        truth_df=truth_df,
        recheck_days=cfg.recheck_days,
        config=cfg,
    )

    elapsed = time.perf_counter() - t_start
    _cur_mem, peak_mem = tracemalloc.get_traced_memory()
    tracemalloc.stop()

    report: dict[str, Any] = {
        "metadata": {
            "dataset_name": dataset_name,
            "obs_sha256": obs_sha,
            "truth_sha256": truth_sha,
            "commit": commit_sha,
            "generated_at_utc": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "split_mode": split,
            "seed": cfg.backtest_bootstrap_seed,
            "elapsed_sec": round(elapsed, 3),
            "peak_memory_mb": round(peak_mem / (1024 * 1024), 2),
            "holdout_window": f"{cfg.backtest_holdout_start}..{cfg.backtest_holdout_end}",
            "holdout_read_count": holdout_tracker.read_count,
            "holdout_warnings": holdout_tracker.warnings_emitted,
            "config": cfg.__dict__,
            "official_eval_verified": (
                {
                    "primary_score": off_report.primary_score,
                    "ceiling_precision_at_20": off_report.ceiling_precision_at_20,
                    "row_recall": off_report.row_recall,
                    "episode_recall": off_report.episode_recall,
                    "share_of_flags_on_delisted": off_report.share_of_flags_on_delisted,
                    "n_store_days_missing": off_report.n_store_days_missing,
                }
                if off_report is not None
                else None
            ),
        },
        "baselines": [b.__dict__ for b in baselines],
        "time_folds": time_folds,
        "holdout": holdout_m.__dict__ if holdout_m is not None else None,
        "store_folds": store_folds,
        "store_folds_pooled": pooled_store_cv.__dict__ if pooled_store_cv is not None else None,
        "breakdowns": breakdowns,
        "ablations": ablations,
        "list_behaviour": {
            "recheck_days": cfg.recheck_days,
            "official": official_behav,
            "product": product_behav,
            "product_metric": product_metric.__dict__,
        },
        "detectability_coverage": detectability_cov.__dict__,
    }

    stem = f"backtest_{commit_sha}_{obs_sha[:12]}"
    json_path = resolved_out / f"{stem}.json"
    md_path = resolved_out / f"{stem}.md"
    json_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    md_path.write_text(_render_backtest_markdown(report), encoding="utf-8")

    if should_write_docs:
        list_doc = repo_root / "docs" / "LIST_BEHAVIOUR.md"
        list_doc.write_text(
            _render_list_behaviour_md(
                dataset_name=dataset_name,
                dataset_sha256=obs_sha,
                official_metric=cur_metric,
                official_behav=official_behav,
                product_metric=product_metric,
                product_behav=product_behav,
                recheck_days=cfg.recheck_days,
            ),
            encoding="utf-8",
        )
        _append_evidence(
            evidence_path=repo_root / "docs" / "EVIDENCE.md",
            command_str=f"uv run python -m cli.backtest --split {split}",
            report=report,
            md_report_path=md_path,
            json_report_path=json_path,
        )

    return md_path, json_path, report


def main() -> int:
    """CLI entrypoint for `make backtest`."""
    parser = argparse.ArgumentParser(
        description="Run leakage-free store-grouped and time-split Phantom Radar backtests."
    )
    parser.add_argument(
        "--split",
        choices=["time", "store", "both"],
        default="both",
        help="Evaluation split mode (default: both).",
    )
    parser.add_argument(
        "--sample",
        action="store_true",
        help="Run CI-safe backtest on committed synthetic sample.",
    )
    parser.add_argument(
        "--data-dir",
        type=Path,
        default=None,
        help="Optional directory overriding RAW_DATA_DIR / data/samples.",
    )
    parser.add_argument(
        "--out-dir",
        type=Path,
        default=None,
        help="Output directory for backtest_<commit>_<datasetHash>.md/.json (default: reports/).",
    )
    parser.add_argument(
        "--skip-ablations",
        action="store_true",
        help="Skip per-layer ablation table for faster checks.",
    )
    args = parser.parse_args()

    md_path, json_path, report = run_backtest_cli(
        split=args.split,
        use_sample=bool(args.sample),
        data_dir=args.data_dir,
        out_dir=args.out_dir,
        skip_ablations=bool(args.skip_ablations),
    )
    cur = next(b for b in report["baselines"] if b["name"].startswith("Current Phantom Radar"))
    cur_ci = _format_ci(cur["precision_at_20"], cur["ci_low"], cur["ci_high"])
    print(f"Dataset: {report['metadata']['dataset_name']}")
    print(
        f"Current Engine p@20 = {cur_ci} "
        f"(row_recall={cur['row_recall']:.4f}, delisted={cur['share_of_flags_on_delisted']:.4f})"
    )
    print(f"Wrote {md_path}")
    print(f"Wrote {json_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
