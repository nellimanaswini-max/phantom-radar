"""Leakage-free backtest suite: baselines, breakdowns, ablations, list behaviour, and CIs."""

from __future__ import annotations

import logging
import subprocess
import sys
import tempfile
from collections import defaultdict
from collections.abc import Mapping, Sequence
from collections.abc import Set as AbstractSet
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from numpy.typing import NDArray

from engine.config import EngineConfig
from engine.demand import (
    ChainSignals,
    detect_closed_store_days,
    estimate_store_demand,
)
from engine.evaluation.runner import run_official_evaluate
from engine.evaluation.splits import (
    BootstrapCI,
    HoldoutAccessTracker,
    StoreFold,
    TimeFold,
    build_rolling_weekly_folds,
    build_stratified_store_folds,
    cluster_bootstrap_ci,
)
from engine.features import build_store_feature_context
from engine.filter import init_filter_state, step_filter_day
from engine.pipeline import EngineCandidate, run_store_pipeline, select_morning_candidates

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class MetricWithCI:
    """Evaluation summary paired with two-stage cluster bootstrap 95% CI."""

    name: str
    precision_at_20: float
    ci_low: float
    ci_high: float
    se: float
    row_recall: float
    episode_recall: float
    share_of_flags_on_delisted: float
    ceiling_precision_at_20: float
    n_store_days: int
    n_stores: int
    n_rows_scored: int
    type_accuracy: float | None = None
    extra: dict[str, Any] | None = None


def _store_day_score_map(
    preds_df: pd.DataFrame,
    truth_df: pd.DataFrame,
) -> tuple[dict[tuple[date, str], float], dict[str, Any]]:
    """Compute exact per-(date, store_id) hits/20 map and aggregate metrics."""
    if truth_df.empty:
        return {}, {
            "precision_at_20": 0.0,
            "ceiling": 0.0,
            "row_recall": 0.0,
            "episode_recall": 0.0,
            "delisted_share": 0.0,
            "n_hits": 0,
            "n_pos_rows": 0,
            "n_pos_eps": 0,
            "n_rows_scored": 0,
            "n_store_days": 0,
            "n_stores": 0,
            "type_accuracy": None,
        }

    t_dates = sorted(truth_df["date"].unique())
    t_stores = sorted(truth_df["store_id"].unique())
    scope = pd.MultiIndex.from_product([t_dates, t_stores], names=["date", "store_id"])
    pos = truth_df[truth_df["label_type"].isin(["phantom", "misplaced"])]

    if preds_df.empty:
        sd_map = {(date.fromisoformat(str(d)), str(s)): 0.0 for d, s in scope}
        n_pos_sd = pos.groupby(["date", "store_id"]).size().reindex(scope, fill_value=0)
        ceiling = float((np.minimum(n_pos_sd, 20) / 20.0).mean())
        return sd_map, {
            "precision_at_20": 0.0,
            "ceiling": ceiling,
            "row_recall": 0.0,
            "episode_recall": 0.0,
            "delisted_share": 0.0,
            "n_hits": 0,
            "n_pos_rows": len(pos),
            "n_pos_eps": int(pos["episode_id"].nunique()),
            "n_rows_scored": 0,
            "n_store_days": len(scope),
            "n_stores": len(t_stores),
            "type_accuracy": None,
        }

    in_scope = preds_df.set_index(["date", "store_id"]).index.isin(scope)
    sub_in = preds_df[in_scope].copy()
    merged = sub_in.merge(
        truth_df[["date", "store_id", "sku_id", "label_type", "episode_id"]],
        on=["date", "store_id", "sku_id"],
        how="left",
    )
    merged["hit"] = merged["label_type"].isin(["phantom", "misplaced"])
    hits_by_sd = merged.groupby(["date", "store_id"])["hit"].sum().reindex(scope, fill_value=0)
    p_by_sd = hits_by_sd / 20.0
    sd_map = {(date.fromisoformat(str(d)), str(s)): float(v) for (d, s), v in p_by_sd.items()}

    n_pos_sd = pos.groupby(["date", "store_id"]).size().reindex(scope, fill_value=0)
    ceiling = float((np.minimum(n_pos_sd, 20) / 20.0).mean())
    total_hits = int(merged["hit"].sum())
    n_pos_rows = len(pos)
    n_pos_eps = int(pos["episode_id"].nunique())
    caught_eps = int(merged.loc[merged["hit"], "episode_id"].nunique())
    delisted_share = (
        float(merged["label_type"].isin(["delisted"]).mean()) if len(merged) > 0 else 0.0
    )

    type_acc: float | None = None
    if "predicted_type" in merged.columns:
        typed = merged[
            merged["label_type"].isin(["phantom", "misplaced", "delisted"])
            & (merged["predicted_type"].astype(str).str.strip() != "")
        ]
        if len(typed) > 0:
            type_acc = float(
                (
                    typed["predicted_type"].astype(str).str.strip().str.lower()
                    == typed["label_type"]
                ).mean()
            )

    return sd_map, {
        "precision_at_20": float(p_by_sd.mean()),
        "ceiling": ceiling,
        "row_recall": (total_hits / n_pos_rows) if n_pos_rows > 0 else 0.0,
        "episode_recall": (caught_eps / n_pos_eps) if n_pos_eps > 0 else 0.0,
        "delisted_share": delisted_share,
        "n_hits": total_hits,
        "n_pos_rows": n_pos_rows,
        "n_pos_eps": n_pos_eps,
        "n_rows_scored": len(merged),
        "n_store_days": len(scope),
        "n_stores": len(t_stores),
        "type_accuracy": type_acc,
    }


def summarize_predictions_with_ci(
    name: str,
    preds_df: pd.DataFrame,
    truth_df: pd.DataFrame,
    *,
    config: EngineConfig | None = None,
    extra: dict[str, Any] | None = None,
) -> MetricWithCI:
    """Compute exact scorer metrics + two-stage cluster bootstrap 95% CI."""
    cfg = config if config is not None else EngineConfig()
    sd_map, agg = _store_day_score_map(preds_df, truth_df)
    ci: BootstrapCI = cluster_bootstrap_ci(sd_map, config=cfg)
    return MetricWithCI(
        name=name,
        precision_at_20=round(agg["precision_at_20"], 6),
        ci_low=round(ci.ci_low, 6),
        ci_high=round(ci.ci_high, 6),
        se=round(ci.se, 6),
        row_recall=round(agg["row_recall"], 6),
        episode_recall=round(agg["episode_recall"], 6),
        share_of_flags_on_delisted=round(agg["delisted_share"], 6),
        ceiling_precision_at_20=round(agg["ceiling"], 6),
        n_store_days=agg["n_store_days"],
        n_stores=agg["n_stores"],
        n_rows_scored=agg["n_rows_scored"],
        type_accuracy=round(agg["type_accuracy"], 6) if agg["type_accuracy"] is not None else None,
        extra=extra,
    )


def _candidates_to_df(cands: Sequence[EngineCandidate]) -> pd.DataFrame:
    if not cands:
        return pd.DataFrame(
            columns=["date", "store_id", "sku_id", "rank", "confidence", "reason", "predicted_type"]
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


def run_official_baseline_cli(
    *,
    baseline_script: Path,
    raw_data_dir: Path,
    n_min_run: int,
    out_dir: Path,
) -> Path:
    """Run unmodified `data/raw/baseline/baseline.py --n-min-run N` on official data."""
    out_dir.mkdir(parents=True, exist_ok=True)
    proc = subprocess.run(  # noqa: S603
        [
            sys.executable,
            str(baseline_script),
            "--data",
            str(raw_data_dir),
            "--out-dir",
            str(out_dir),
            "--n-min-run",
            str(n_min_run),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(
            f"Official baseline.py (N={n_min_run}) failed ({proc.returncode}): "
            f"{proc.stdout}\n{proc.stderr}"
        )
    return out_dir / "R1_predictions_dev.csv"


def run_simple_baseline_rules(
    *,
    store_ids: Sequence[str],
    dates: Sequence[date],
    sku_ids: Sequence[str],
    store_data: Mapping[str, tuple[NDArray[np.float64], NDArray[np.float64], NDArray[np.bool_]]],
    emit_dates: frozenset[date],
    rule: str,
    n_min_run: int = 7,
    lookback: int = 28,
) -> pd.DataFrame:
    """Run `longest_silence`, `rate_x_silence`, or `baseline_n` identically from `< D` arrays.

    `store_data[sid]` holds `(units_sold, on_hand, recorded)` shapes `(n_skus, n_days)`.
    """
    rows: list[dict[str, Any]] = []
    date_idx_map = {d: i for i, d in enumerate(dates)}

    for sid in store_ids:
        u_raw, oh_raw, rec = store_data[sid]
        n_skus, n_days = u_raw.shape
        sales = np.where(rec & np.isfinite(u_raw), np.maximum(0.0, u_raw), 0.0)

        # Causal ffill of on_hand along time axis matching baseline.py
        oh_ff = np.full((n_skus, n_days), np.nan, dtype=np.float64)
        cur_oh = np.full(n_skus, np.nan, dtype=np.float64)
        for t in range(n_days):
            valid_t = rec[:, t] & np.isfinite(oh_raw[:, t])
            cur_oh = np.where(valid_t, oh_raw[:, t], cur_oh)
            oh_ff[:, t] = cur_oh

        run_mat = np.zeros((n_skus, n_days), dtype=np.int64)
        r_vec = np.zeros(n_skus, dtype=np.int64)
        for t in range(n_days):
            r_vec = np.where(sales[:, t] == 0.0, r_vec + 1, 0)
            run_mat[:, t] = r_vec

        cs = np.hstack([np.zeros((n_skus, 1), dtype=np.float64), np.cumsum(sales, axis=1)])

        for target_d in sorted(emit_dates):
            prev_d = target_d - timedelta(days=1)
            t = date_idx_map.get(prev_d, -1)
            if t < 0:
                continue
            run_t = run_mat[:, t]
            oh_t = oh_ff[:, t]
            s_idx = np.clip(t - run_t + 1, 0, n_days)
            lo = np.clip(s_idx - lookback, 0, None)
            span = s_idx - lo
            rate_t = np.where(
                span >= 7,
                (cs[np.arange(n_skus), s_idx] - cs[np.arange(n_skus), lo]) / np.maximum(span, 1),
                np.nan,
            )

            if rule == "longest_silence":
                score_t = run_t.astype(np.float64)
                ok = (run_t >= 1) & np.isfinite(oh_t) & (oh_t > 0.0)
            elif rule == "rate_x_silence":
                score_t = np.where(np.isfinite(rate_t), rate_t * run_t, 0.0)
                ok = (run_t >= 1) & np.isfinite(oh_t) & (oh_t > 0.0) & (score_t > 0.0)
            elif rule == "baseline_n":
                score_t = np.where(np.isfinite(rate_t), rate_t * run_t, np.nan)
                ok = (run_t >= n_min_run) & np.isfinite(oh_t) & (oh_t > 0.0) & (score_t > 0.0)
            else:
                raise ValueError(f"Unknown baseline rule: {rule!r}")

            idxs = np.flatnonzero(ok)
            if len(idxs) == 0:
                continue
            # Sort strictly descending by score, tie-break by sku_id asc
            ordered = sorted(
                ((float(score_t[k]), sku_ids[int(k)], int(k)) for k in idxs),
                key=lambda item: (-item[0], item[1]),
            )[:20]
            for rnk, (sc, kid, k) in enumerate(ordered, start=1):
                conf = round(1.0 - float(np.exp(-min(50.0, max(0.0, sc)))), 4)
                if rule == "longest_silence":
                    conf = round(min(1.0, max(0.0, sc / 30.0)), 4)
                rows.append(
                    {
                        "date": target_d.isoformat(),
                        "store_id": sid,
                        "sku_id": kid,
                        "rank": rnk,
                        "confidence": conf,
                        "reason": (
                            f"Zero sales for {int(run_t[k])} days with {int(oh_t[k])} units "
                            f"on hand ({rule})."
                        ),
                        "predicted_type": "",
                    }
                )
    return pd.DataFrame(rows)


def evaluate_time_splits(
    *,
    preds_df: pd.DataFrame,
    truth_df: pd.DataFrame,
    dev_start: date,
    dev_end: date,
    holdout_tracker: HoldoutAccessTracker,
    config: EngineConfig | None = None,
    official_evaluate_script: Path | None = None,
) -> tuple[list[dict[str, Any]], MetricWithCI | None]:
    """Evaluate rolling weekly tuning folds (< holdout) and the held-out block once."""
    cfg = config if config is not None else EngineConfig()
    tuning_folds: list[TimeFold] = build_rolling_weekly_folds(
        dev_start=dev_start,
        dev_end=dev_end,
        config=cfg,
        include_holdout=False,
    )
    weekly_rows: list[dict[str, Any]] = []
    for fold in tuning_folds:
        # Guard check: tuning folds must never touch holdout
        holdout_tracker.check_access(
            [fold.eval_start, fold.eval_end],
            for_tuning=True,
            purpose=f"time_fold_{fold.fold_id}",
        )
        t_sub = truth_df[
            (truth_df["date"] >= fold.eval_start.isoformat())
            & (truth_df["date"] <= fold.eval_end.isoformat())
        ]
        if t_sub.empty:
            continue
        p_sub = preds_df[
            (preds_df["date"] >= fold.eval_start.isoformat())
            & (preds_df["date"] <= fold.eval_end.isoformat())
        ]
        m = summarize_predictions_with_ci(f"Week {fold.fold_id}", p_sub, t_sub, config=cfg)
        weekly_rows.append(
            {
                "fold_id": fold.fold_id,
                "train_end": fold.train_end.isoformat(),
                "eval_start": fold.eval_start.isoformat(),
                "eval_end": fold.eval_end.isoformat(),
                "precision_at_20": m.precision_at_20,
                "ci_low": m.ci_low,
                "ci_high": m.ci_high,
                "row_recall": m.row_recall,
                "delisted_share": m.share_of_flags_on_delisted,
                "n_store_days": m.n_store_days,
            }
        )

    h_start = date.fromisoformat(cfg.backtest_holdout_start)
    h_end = date.fromisoformat(cfg.backtest_holdout_end)
    t_hold = truth_df[
        (truth_df["date"] >= h_start.isoformat()) & (truth_df["date"] <= h_end.isoformat())
    ]
    holdout_metric: MetricWithCI | None = None
    if not t_hold.empty:
        holdout_tracker.check_access(
            [h_start, h_end],
            for_tuning=False,
            purpose="final holdout evaluation",
        )
        p_hold = preds_df[
            (preds_df["date"] >= h_start.isoformat()) & (preds_df["date"] <= h_end.isoformat())
        ]
        extra_h: dict[str, Any] = {
            "holdout_start": h_start.isoformat(),
            "holdout_end": h_end.isoformat(),
        }
        if (
            official_evaluate_script is not None
            and official_evaluate_script.is_file()
            and not p_hold.empty
        ):
            with tempfile.TemporaryDirectory() as tmp:
                sub_p = Path(tmp) / "hold_sub.csv"
                tr_p = Path(tmp) / "hold_truth.csv"
                p_hold.to_csv(sub_p, index=False)
                t_hold.to_csv(tr_p, index=False)
                off = run_official_evaluate(
                    submission_path=sub_p,
                    truth_path=tr_p,
                    evaluate_script=official_evaluate_script,
                )
                extra_h["official_primary_score"] = off.primary_score
        holdout_metric = summarize_predictions_with_ci(
            "Holdout (2026-08-13..2026-09-02)", p_hold, t_hold, config=cfg, extra=extra_h
        )
    return weekly_rows, holdout_metric


def evaluate_store_grouped_folds(
    *,
    dev_store_formats: Mapping[str, str],
    dates: Sequence[date],
    sku_ids: Sequence[str],
    store_data: Mapping[
        str,
        tuple[
            NDArray[np.float64],
            NDArray[np.float64],
            NDArray[np.bool_],
            NDArray[np.bool_],
        ],
    ],
    sku_categories: Sequence[str | None] | Mapping[str, str | None] | None,
    sku_margins: Sequence[float | None] | Mapping[str, float | None] | None,
    emit_dates: frozenset[date],
    truth_df: pd.DataFrame,
    config: EngineConfig | None = None,
) -> tuple[list[dict[str, Any]], MetricWithCI]:
    """Run 5-fold format-stratified store CV where peer accumulator sees train stores only."""
    from engine.demand import ChainSignalAccumulator

    cfg = EngineConfig(
        **(
            {
                **(config or EngineConfig()).__dict__,
                "official_slot_fill": True,
                "use_target_day_promo": False,
            }
        )
    )
    folds: list[StoreFold] = build_stratified_store_folds(dev_store_formats, config=cfg)
    fold_rows: list[dict[str, Any]] = []
    all_oos_preds: list[pd.DataFrame] = []

    for fold in folds:
        # Strict isolation: train_stores only for peer/chain accumulation
        if set(fold.train_stores) & set(fold.eval_stores):
            raise ValueError("Store fold leak: train_stores overlaps eval_stores.")
        acc = ChainSignalAccumulator(dates=list(dates), sku_ids=list(sku_ids), config=cfg)
        for tr_sid in fold.train_stores:
            u, oh, _op, rec = store_data[tr_sid]
            acc.add_store(
                store_format=dev_store_formats.get(tr_sid, "Market"),
                units_sold=u,
                on_hand=oh,
                recorded=rec,
            )
        chain_signals = acc.build()

        fold_cands: list[EngineCandidate] = []
        for ev_sid in fold.eval_stores:
            u, oh, op, rec = store_data[ev_sid]
            res = run_store_pipeline(
                store_id=ev_sid,
                dates=dates,
                sku_ids=sku_ids,
                units_sold=u,
                on_hand=oh,
                recorded=rec,
                on_promo=op,
                store_format=dev_store_formats.get(ev_sid, "Market"),
                chain_signals=chain_signals,
                sku_categories=sku_categories,
                sku_margins=sku_margins,
                config=cfg,
                log_disabled_features=False,
                official_slot_fill=True,
                emit_dates=emit_dates,
            )
            fold_cands.extend(res.candidates)

        f_df = _candidates_to_df(fold_cands)
        all_oos_preds.append(f_df)
        t_fold = truth_df[truth_df["store_id"].isin(fold.eval_stores)]
        m = summarize_predictions_with_ci(f"StoreFold-{fold.fold_id}", f_df, t_fold, config=cfg)
        fold_rows.append(
            {
                "fold_id": fold.fold_id,
                "eval_stores": list(fold.eval_stores),
                "eval_format_counts": fold.eval_format_counts,
                "precision_at_20": m.precision_at_20,
                "ci_low": m.ci_low,
                "ci_high": m.ci_high,
                "row_recall": m.row_recall,
                "episode_recall": m.episode_recall,
                "delisted_share": m.share_of_flags_on_delisted,
                "n_store_days": m.n_store_days,
            }
        )

    pooled_df = pd.concat(all_oos_preds, ignore_index=True) if all_oos_preds else pd.DataFrame()
    pooled_m = summarize_predictions_with_ci("Store-CV Pooled", pooled_df, truth_df, config=cfg)
    return fold_rows, pooled_m


def compute_breakdowns(
    *,
    preds_df: pd.DataFrame,
    truth_df: pd.DataFrame,
    store_formats: Mapping[str, str],
    store_regions: Mapping[str, str] | None = None,
    sku_metadata_df: pd.DataFrame | None = None,
    config: EngineConfig | None = None,
) -> dict[str, Any]:
    """Compute per-store, per-format, label-type, weekday, month-w1, volume & frozen breakdowns."""
    cfg = config if config is not None else EngineConfig()

    # 1. Per-store breakdown
    per_store: list[dict[str, Any]] = []
    for sid in sorted(truth_df["store_id"].unique()):
        t_s = truth_df[truth_df["store_id"] == sid]
        p_s = preds_df[preds_df["store_id"] == sid]
        m = summarize_predictions_with_ci(sid, p_s, t_s, config=cfg)
        per_store.append(
            {
                "store_id": sid,
                "format": store_formats.get(sid, "Unknown"),
                "region": store_regions.get(sid, "Unknown") if store_regions else "Unknown",
                "precision_at_20": m.precision_at_20,
                "ci_low": m.ci_low,
                "ci_high": m.ci_high,
                "row_recall": m.row_recall,
                "episode_recall": m.episode_recall,
                "delisted_share": m.share_of_flags_on_delisted,
                "ceiling": m.ceiling_precision_at_20,
            }
        )

    # 2. Per-format breakdown
    per_format: list[dict[str, Any]] = []
    fmt_groups: dict[str, list[str]] = defaultdict(list)
    for sid in sorted(truth_df["store_id"].unique()):
        fmt_groups[store_formats.get(sid, "Unknown")].append(sid)
    for fmt, sids in sorted(fmt_groups.items()):
        t_f = truth_df[truth_df["store_id"].isin(sids)]
        p_f = preds_df[preds_df["store_id"].isin(sids)]
        m = summarize_predictions_with_ci(fmt, p_f, t_f, config=cfg)
        per_format.append(
            {
                "format": fmt,
                "n_stores": len(sids),
                "precision_at_20": m.precision_at_20,
                "ci_low": m.ci_low,
                "ci_high": m.ci_high,
                "row_recall": m.row_recall,
                "episode_recall": m.episode_recall,
                "delisted_share": m.share_of_flags_on_delisted,
            }
        )

    # 3. Per-label-type recall & delisted decoy share
    merged = preds_df.merge(
        truth_df[["date", "store_id", "sku_id", "label_type", "episode_id"]],
        on=["date", "store_id", "sku_id"],
        how="left",
    )
    per_label_type: list[dict[str, Any]] = []
    for lbl in ("phantom", "misplaced", "delisted"):
        t_lbl = truth_df[truth_df["label_type"] == lbl]
        m_lbl = merged[merged["label_type"] == lbl]
        n_tr = len(t_lbl)
        n_ep = int(t_lbl["episode_id"].nunique())
        n_flg = len(m_lbl)
        caught_ep = int(m_lbl["episode_id"].nunique()) if n_flg > 0 else 0
        per_label_type.append(
            {
                "label_type": lbl,
                "truth_rows": n_tr,
                "truth_episodes": n_ep,
                "flagged_rows": n_flg,
                "row_recall": round(n_flg / n_tr, 6) if n_tr > 0 else 0.0,
                "episode_recall": round(caught_ep / n_ep, 6) if n_ep > 0 else 0.0,
                "share_of_total_flags": round(n_flg / len(merged), 6) if len(merged) > 0 else 0.0,
            }
        )

    # 4. Per weekday & 5. First week of month (day 1..7) vs rest (day >= 8)
    truth_dates = pd.to_datetime(truth_df["date"])
    truth_w_df = truth_df.copy()
    truth_w_df["_dow"] = truth_dates.dt.day_name()
    truth_w_df["_dom"] = truth_dates.dt.day
    preds_w_df = preds_df.copy()
    if not preds_w_df.empty:
        p_dt = pd.to_datetime(preds_w_df["date"])
        preds_w_df["_dow"] = p_dt.dt.day_name()
        preds_w_df["_dom"] = p_dt.dt.day
    else:
        preds_w_df["_dow"] = ""
        preds_w_df["_dom"] = 0

    dow_order = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
    per_weekday: list[dict[str, Any]] = []
    for dow in dow_order:
        t_d = truth_w_df[truth_w_df["_dow"] == dow]
        if t_d.empty:
            continue
        p_d = preds_w_df[preds_w_df["_dow"] == dow]
        m = summarize_predictions_with_ci(dow, p_d, t_d, config=cfg)
        per_weekday.append(
            {
                "weekday": dow,
                "precision_at_20": m.precision_at_20,
                "ci_low": m.ci_low,
                "ci_high": m.ci_high,
                "row_recall": m.row_recall,
                "n_store_days": m.n_store_days,
            }
        )

    month_slices: list[dict[str, Any]] = []
    for label, cond_t, cond_p in [
        ("First week of month (days 1-7)", truth_w_df["_dom"] <= 7, preds_w_df["_dom"] <= 7),
        ("Rest of month (days 8+)", truth_w_df["_dom"] > 7, preds_w_df["_dom"] > 7),
    ]:
        t_m = truth_w_df[cond_t]
        p_m = preds_w_df[cond_p]
        if t_m.empty:
            continue
        m = summarize_predictions_with_ci(label, p_m, t_m, config=cfg)
        month_slices.append(
            {
                "window": label,
                "precision_at_20": m.precision_at_20,
                "ci_low": m.ci_low,
                "ci_high": m.ci_high,
                "ceiling": m.ceiling_precision_at_20,
                "row_recall": m.row_recall,
                "n_store_days": m.n_store_days,
            }
        )

    # 6. Volume split & 7. Days since last on-hand change (when sku_metadata_df is supplied)
    volume_buckets: list[dict[str, Any]] = []
    frozen_buckets: list[dict[str, Any]] = []
    if sku_metadata_df is not None and not sku_metadata_df.empty:
        # Join merged predictions and truth with causal per-(date, store_id, sku_id) features
        m_feat = merged.merge(sku_metadata_df, on=["date", "store_id", "sku_id"], how="left")
        t_feat = truth_df[truth_df["label_type"].isin(["phantom", "misplaced"])].merge(
            sku_metadata_df, on=["date", "store_id", "sku_id"], how="left"
        )
        m_feat["hit"] = m_feat["label_type"].isin(["phantom", "misplaced"])
        for v_lbl, lo_v, hi_v in [
            ("Low-volume (< 1.0/day)", -1.0, 1.0),
            ("High-volume (>= 1.0/day)", 1.0, 1e9),
        ]:
            mf = m_feat[(m_feat["pre_rate"] >= lo_v) & (m_feat["pre_rate"] < hi_v)]
            tf = t_feat[(t_feat["pre_rate"] >= lo_v) & (t_feat["pre_rate"] < hi_v)]
            n_flagged = len(mf)
            n_hits = int(mf["hit"].sum()) if n_flagged > 0 else 0
            volume_buckets.append(
                {
                    "bucket": v_lbl,
                    "flagged_rows": n_flagged,
                    "hits": n_hits,
                    "flag_hit_rate": round(n_hits / n_flagged, 6) if n_flagged > 0 else 0.0,
                    "truth_positives": len(tf),
                    "recall_within_bucket": round(n_hits / len(tf), 6) if len(tf) > 0 else 0.0,
                }
            )

        for f_lbl, lo_f, hi_f in [
            ("0-3 days flat stock", 0, 4),
            ("4-7 days flat stock", 4, 8),
            ("8-14 days flat stock", 8, 15),
            ("15+ days flat stock", 15, 100000),
        ]:
            mf = m_feat[(m_feat["frozen_days"] >= lo_f) & (m_feat["frozen_days"] < hi_f)]
            n_flagged = len(mf)
            n_hits = int(mf["hit"].sum()) if n_flagged > 0 else 0
            n_del = int((mf["label_type"] == "delisted").sum()) if n_flagged > 0 else 0
            frozen_buckets.append(
                {
                    "bucket": f_lbl,
                    "flagged_rows": n_flagged,
                    "hits": n_hits,
                    "flag_hit_rate": round(n_hits / n_flagged, 6) if n_flagged > 0 else 0.0,
                    "delisted_share": round(n_del / n_flagged, 6) if n_flagged > 0 else 0.0,
                }
            )

    return {
        "per_store": per_store,
        "per_format": per_format,
        "per_label_type": per_label_type,
        "per_weekday": per_weekday,
        "month_week1_vs_rest": month_slices,
        "volume_buckets": volume_buckets,
        "frozen_stock_buckets": frozen_buckets,
    }


def run_layer_ablations(
    *,
    dev_stores: Sequence[str],
    dates: Sequence[date],
    sku_ids: Sequence[str],
    store_data: Mapping[
        str,
        tuple[
            NDArray[np.float64],
            NDArray[np.float64],
            NDArray[np.bool_],
            NDArray[np.bool_],
        ],
    ],
    store_formats: Mapping[str, str],
    chain_signals: ChainSignals | None,
    sku_categories: Sequence[str | None] | Mapping[str, str | None] | None,
    sku_margins: Sequence[float | None] | Mapping[str, float | None] | None,
    emit_dates: frozenset[date],
    truth_df: pd.DataFrame,
    base_config: EngineConfig | None = None,
    full_metric: MetricWithCI | None = None,
) -> list[dict[str, Any]]:
    """Run per-layer ablation table against full current engine on the dev stores."""
    from engine.features import StoreFeatureContext
    from engine.filter import FilterDayState

    cfg_full = EngineConfig(
        **(
            {
                **(base_config or EngineConfig()).__dict__,
                "official_slot_fill": True,
                "use_target_day_promo": False,
            }
        )
    )

    cached_base_snaps: list[
        tuple[
            str,
            date,
            int,
            FilterDayState,
            NDArray[np.float64],
            NDArray[np.bool_],
            StoreFeatureContext,
        ]
    ] = []

    def _build_base_snaps() -> None:
        if cached_base_snaps:
            return
        for sid in dev_stores:
            u, oh, op, rec = store_data[sid]
            dem = estimate_store_demand(
                dates=list(dates),
                sku_ids=list(sku_ids),
                store_format=store_formats.get(sid, "Market"),
                units_sold=u,
                on_hand=oh,
                on_promo=op,
                recorded=rec,
                chain_signals=chain_signals,
                config=cfg_full,
            )
            fctx = build_store_feature_context(
                dates=dates,
                sku_ids=sku_ids,
                units_sold=u,
                on_hand=oh,
                recorded=rec,
                on_promo=op,
                chain_signals=chain_signals,
                sku_categories=sku_categories,
                config=cfg_full,
                log_disabled=False,
            )
            closed = detect_closed_store_days(
                units_sold=u, recorded=rec, min_skus=cfg_full.closed_day_min_skus
            )
            state = init_filter_state(sku_ids, config=cfg_full)
            for d_idx, td in enumerate(dates):
                if td in emit_dates:
                    cached_base_snaps.append(
                        (
                            sid,
                            td,
                            d_idx,
                            state.copy(),
                            dem.expected_demand[:, d_idx],
                            dem.abstain[:, d_idx],
                            fctx,
                        )
                    )
                step = step_filter_day(
                    state,
                    current_date=td,
                    units_sold=u[:, d_idx],
                    on_hand=oh[:, d_idx],
                    recorded=rec[:, d_idx],
                    expected_demand=dem.expected_demand[:, d_idx],
                    dispersion=dem.dispersion[:, d_idx],
                    abstain=dem.abstain[:, d_idx],
                    config=cfg_full,
                    is_closed_store_day=bool(closed[d_idx]),
                )
                state = step.state

    def _run_from_snaps(
        label: str,
        cfg: EngineConfig,
        *,
        use_pre_rate_lost: bool,
        systemic_skus_by_date: Mapping[date, AbstractSet[str]] | None = None,
    ) -> MetricWithCI:
        _build_base_snaps()
        all_cands: list[EngineCandidate] = []
        for sid, td, d_idx, st, exp_d, abst_d, fctx in cached_base_snaps:
            exp_lost_override = (
                None
                if use_pre_rate_lost
                else np.where(
                    st.get_cum_demand_lost() > 0.0,
                    st.get_cum_demand_lost(),
                    np.where(np.isfinite(exp_d), exp_d, 0.0) * st.silent_days.astype(np.float64),
                )
            )
            day_cands = select_morning_candidates(
                store_id=sid,
                target_date=td,
                state_before_day=st,
                expected_demand=exp_d,
                abstain=abst_d,
                expected_lost_units=exp_lost_override,
                feature_context=fctx,
                day_idx=d_idx,
                systemic_skus=(
                    systemic_skus_by_date.get(td) if systemic_skus_by_date is not None else None
                ),
                config=cfg,
                official_slot_fill=True,
            )
            all_cands.extend(day_cands)
        df = _candidates_to_df(all_cands)
        return summarize_predictions_with_ci(label, df, truth_df, config=cfg)

    def _run_variant(
        label: str,
        cfg: EngineConfig,
        use_chain: bool = True,
        use_pre_rate_lost: bool = True,
        systemic_skus_by_date: Mapping[date, AbstractSet[str]] | None = None,
    ) -> MetricWithCI:
        if (
            use_chain
            and cfg == cfg_full
            and use_pre_rate_lost
            and systemic_skus_by_date is None
            and full_metric is not None
        ):
            return full_metric
        if use_chain and (
            cfg.weekday_min_factor == cfg_full.weekday_min_factor
            and cfg.weekday_max_factor == cfg_full.weekday_max_factor
            and cfg.promo_min_lift == cfg_full.promo_min_lift
            and cfg.promo_max_lift == cfg_full.promo_max_lift
            and cfg.trend_damping == cfg_full.trend_damping
        ):
            return _run_from_snaps(
                label,
                cfg,
                use_pre_rate_lost=use_pre_rate_lost,
                systemic_skus_by_date=systemic_skus_by_date,
            )
        all_cands: list[EngineCandidate] = []
        csig = chain_signals if use_chain else None
        for sid in dev_stores:
            u, oh, op, rec = store_data[sid]
            dem = estimate_store_demand(
                dates=list(dates),
                sku_ids=list(sku_ids),
                store_format=store_formats.get(sid, "Market"),
                units_sold=u,
                on_hand=oh,
                on_promo=op,
                recorded=rec,
                chain_signals=csig,
                config=cfg,
            )
            fctx = build_store_feature_context(
                dates=dates,
                sku_ids=sku_ids,
                units_sold=u,
                on_hand=oh,
                recorded=rec,
                on_promo=op,
                chain_signals=csig,
                sku_categories=sku_categories,
                config=cfg,
                log_disabled=False,
            )
            closed = detect_closed_store_days(
                units_sold=u, recorded=rec, min_skus=cfg.closed_day_min_skus
            )
            state = init_filter_state(sku_ids, config=cfg)
            for d_idx, td in enumerate(dates):
                if td in emit_dates:
                    day_cands = select_morning_candidates(
                        store_id=sid,
                        target_date=td,
                        state_before_day=state,
                        expected_demand=dem.expected_demand[:, d_idx],
                        abstain=dem.abstain[:, d_idx],
                        expected_lost_units=None,
                        feature_context=fctx,
                        day_idx=d_idx,
                        config=cfg,
                        official_slot_fill=True,
                    )
                    all_cands.extend(day_cands)
                step = step_filter_day(
                    state,
                    current_date=td,
                    units_sold=u[:, d_idx],
                    on_hand=oh[:, d_idx],
                    recorded=rec[:, d_idx],
                    expected_demand=dem.expected_demand[:, d_idx],
                    dispersion=dem.dispersion[:, d_idx],
                    abstain=dem.abstain[:, d_idx],
                    config=cfg,
                    is_closed_store_day=bool(closed[d_idx]),
                )
                state = step.state
        df = _candidates_to_df(all_cands)
        return summarize_predictions_with_ci(label, df, truth_df, config=cfg)

    variants: list[tuple[str, EngineConfig, bool, bool]] = [
        ("Full Phantom Radar (current)", cfg_full, True, True),
        (
            "- Decoy demotion (decoy_policy=none)",
            EngineConfig(**{**cfg_full.__dict__, "decoy_policy": "none"}),
            True,
            True,
        ),
        (
            "- Unclipped log-odds tie-break",
            EngineConfig(**{**cfg_full.__dict__, "optimise_log_odds_weight": 0.0}),
            True,
            True,
        ),
        (
            "- Pre-run 28d local rate (demand.py only)",
            cfg_full,
            True,
            False,
        ),
        (
            "- Weekday/promo/trend adjustments",
            EngineConfig(
                **{
                    **cfg_full.__dict__,
                    "weekday_min_factor": 1.0,
                    "weekday_max_factor": 1.0,
                    "promo_min_lift": 1.0,
                    "promo_max_lift": 1.0,
                    "trend_damping": 0.0,
                }
            ),
            True,
            True,
        ),
        (
            "- Peer-store & chain signals",
            cfg_full,
            False,
            True,
        ),
    ]

    # Build early-window calibrated systemic routing map strictly using < min(emit_dates)
    from engine.systemic import (
        SystemicSignalAccumulator,
        collect_store_morning_systemic_inputs,
    )

    sys_acc = SystemicSignalAccumulator(dates=dates, sku_ids=sku_ids, config=cfg_full)
    for sid in dev_stores:
        u, oh, op, rec = store_data[sid]
        post_b, sil_b, oh_b, lost_b, elig_b = collect_store_morning_systemic_inputs(
            dates=dates,
            sku_ids=sku_ids,
            store_format=store_formats.get(sid, "Market"),
            units_sold=u,
            on_hand=oh,
            recorded=rec,
            on_promo=op,
            chain_signals=chain_signals,
            config=cfg_full,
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
    early_cutoff = min(emit_dates) if emit_dates else dates[-1]
    cal_sys = sys_acc.calibrate_thresholds_before(cutoff_date=early_cutoff)
    sys_res = sys_acc.build(
        share_threshold=cal_sys.share_threshold,
        min_duration_days=cal_sys.min_duration_days,
    )
    sys_on_cfg = EngineConfig(
        **{
            **cfg_full.__dict__,
            "systemic_router_enabled": True,
            "systemic_share_threshold": cal_sys.share_threshold,
            "systemic_min_duration_days": cal_sys.min_duration_days,
        }
    )
    sys_off_cfg = EngineConfig(**{**cfg_full.__dict__, "systemic_router_enabled": False})

    base_sys_map = sys_res.systemic_skus_by_date if cfg_full.systemic_router_enabled else None
    variants_with_sys: list[
        tuple[str, EngineConfig, bool, bool, Mapping[date, AbstractSet[str]] | None]
    ] = []
    for name, v_cfg, use_ch, use_pre in variants:
        variants_with_sys.append((name, v_cfg, use_ch, use_pre, base_sys_map))
    variants_with_sys.append(
        (
            f"+ Systemic router ON (share>={cal_sys.share_threshold:.2f}, "
            f"dur>={cal_sys.min_duration_days}d)",
            sys_on_cfg,
            True,
            True,
            sys_res.systemic_skus_by_date,
        )
    )
    variants_with_sys.append(
        (
            "- Systemic router OFF",
            sys_off_cfg,
            True,
            True,
            None,
        )
    )

    results: list[dict[str, Any]] = []
    full_p20: float | None = None
    for name, v_cfg, use_ch, use_pre, sys_map in variants_with_sys:
        m = _run_variant(
            name,
            v_cfg,
            use_chain=use_ch,
            use_pre_rate_lost=use_pre,
            systemic_skus_by_date=sys_map,
        )
        if full_p20 is None:
            full_p20 = m.precision_at_20
        results.append(
            {
                "variant": name,
                "precision_at_20": m.precision_at_20,
                "delta_vs_full": round(m.precision_at_20 - full_p20, 6),
                "ci_low": m.ci_low,
                "ci_high": m.ci_high,
                "row_recall": m.row_recall,
                "episode_recall": m.episode_recall,
                "delisted_share": m.share_of_flags_on_delisted,
            }
        )
    return results


def measure_list_behaviour(
    preds_df: pd.DataFrame,
    truth_df: pd.DataFrame,
) -> dict[str, Any]:
    """Compute real-world list stability, persistence, repeat vs new hits, and manager load."""
    if preds_df.empty:
        return {
            "mean_yesterday_overlap_share": 0.0,
            "median_consecutive_days_listed": 0.0,
            "p75_consecutive_days_listed": 0.0,
            "p90_consecutive_days_listed": 0.0,
            "distinct_shelves_per_store_week": 0.0,
            "total_hits": 0,
            "first_time_flag_count": 0,
            "repeat_flag_count": 0,
            "first_time_hit_count": 0,
            "repeat_hit_count": 0,
            "share_of_hits_repeat": 0.0,
            "share_of_hits_new_episode": 0.0,
            "first_time_hit_rate": 0.0,
            "repeat_hit_rate": 0.0,
        }

    # Restrict to dev-labelled stores present in truth if truth is supplied
    target_stores = (
        set(truth_df["store_id"].unique())
        if not truth_df.empty
        else set(preds_df["store_id"].unique())
    )
    df = preds_df[preds_df["store_id"].isin(target_stores)].copy()
    truth_pos = truth_df[truth_df["label_type"].isin(["phantom", "misplaced"])]
    pos_keys = set(zip(truth_pos["date"], truth_pos["store_id"], truth_pos["sku_id"], strict=True))
    ep_map = {
        (r["date"], r["store_id"], r["sku_id"]): r["episode_id"] for _, r in truth_pos.iterrows()
    }

    overlaps: list[float] = []
    streak_lengths: list[int] = []
    distinct_weekly_counts: list[int] = []

    first_flags = 0
    repeat_flags = 0
    first_hits = 0
    repeat_hits = 0
    new_episode_hits = 0
    seen_episodes: set[str] = set()

    for sid in sorted(target_stores):
        sdf = df[df["store_id"] == sid].sort_values(["date", "rank"])
        by_day: dict[date, list[str]] = defaultdict(list)
        for row in sdf.itertuples(index=False):
            by_day[date.fromisoformat(str(row.date))].append(str(row.sku_id))
        ordered_days = sorted(by_day.keys())

        prev_set: set[str] = set()
        active_streaks: dict[str, int] = {}
        week_buckets: dict[tuple[int, int], set[str]] = defaultdict(set)

        for d in ordered_days:
            cur_list = by_day[d]
            cur_set = set(cur_list)
            if prev_set:
                overlaps.append(len(cur_set & prev_set) / max(1, len(cur_list)))

            # Weekly distinct shelves checked per store (ISO year-week)
            iso_cal = d.isocalendar()
            week_buckets[(iso_cal[0], iso_cal[1])].update(cur_list)

            # End streaks for SKUs that dropped out today
            dropped = [k for k in active_streaks if k not in cur_set]
            for k in dropped:
                streak_lengths.append(active_streaks.pop(k))

            for k in cur_list:
                is_repeat = k in prev_set
                is_hit = (d.isoformat(), sid, k) in pos_keys
                if is_repeat:
                    active_streaks[k] = active_streaks.get(k, 1) + 1
                    repeat_flags += 1
                    if is_hit:
                        repeat_hits += 1
                else:
                    active_streaks[k] = 1
                    first_flags += 1
                    if is_hit:
                        first_hits += 1

                if is_hit:
                    ep_id = ep_map[(d.isoformat(), sid, k)]
                    if ep_id not in seen_episodes:
                        seen_episodes.add(ep_id)
                        new_episode_hits += 1

            prev_set = cur_set

        for rem_len in active_streaks.values():
            streak_lengths.append(rem_len)
        distinct_weekly_counts.extend(len(s) for s in week_buckets.values())

    total_hits = first_hits + repeat_hits
    s_arr = np.asarray(streak_lengths, dtype=np.float64) if streak_lengths else np.zeros(1)
    return {
        "mean_yesterday_overlap_share": round(float(np.mean(overlaps)) if overlaps else 0.0, 6),
        "median_consecutive_days_listed": round(float(np.median(s_arr)), 2),
        "p75_consecutive_days_listed": round(float(np.percentile(s_arr, 75)), 2),
        "p90_consecutive_days_listed": round(float(np.percentile(s_arr, 90)), 2),
        "distinct_shelves_per_store_week": round(
            float(np.mean(distinct_weekly_counts)) if distinct_weekly_counts else 0.0, 2
        ),
        "total_hits": int(total_hits),
        "first_time_flag_count": int(first_flags),
        "repeat_flag_count": int(repeat_flags),
        "first_time_hit_count": int(first_hits),
        "repeat_hit_count": int(repeat_hits),
        "share_of_hits_repeat": round(repeat_hits / total_hits, 6) if total_hits > 0 else 0.0,
        "share_of_hits_new_episode": (
            round(new_episode_hits / total_hits, 6) if total_hits > 0 else 0.0
        ),
        "first_time_hit_rate": round(first_hits / first_flags, 6) if first_flags > 0 else 0.0,
        "repeat_hit_rate": round(repeat_hits / repeat_flags, 6) if repeat_flags > 0 else 0.0,
    }


def simulate_product_repeat_policy(
    *,
    dev_stores: Sequence[str],
    dates: Sequence[date],
    sku_ids: Sequence[str],
    store_data: Mapping[
        str,
        tuple[
            NDArray[np.float64],
            NDArray[np.float64],
            NDArray[np.bool_],
            NDArray[np.bool_],
        ],
    ],
    store_formats: Mapping[str, str],
    chain_signals: ChainSignals | None,
    sku_categories: Sequence[str | None] | Mapping[str, str | None] | None,
    sku_margins: Sequence[float | None] | Mapping[str, float | None] | None,
    emit_dates: frozenset[date],
    truth_df: pd.DataFrame,
    recheck_days: int = 7,
    config: EngineConfig | None = None,
) -> tuple[MetricWithCI, dict[str, Any]]:
    """Simulate `repeat_policy='product'` (verified-clean flags enter `recheck_days` cooldown)."""
    cfg_prod = EngineConfig(
        **(
            {
                **(config or EngineConfig()).__dict__,
                "repeat_policy": "product",
                "recheck_days": recheck_days,
                "official_slot_fill": False,
                "use_target_day_promo": False,
            }
        )
    )
    truth_pos = truth_df[truth_df["label_type"].isin(["phantom", "misplaced"])]
    pos_keys = set(zip(truth_pos["date"], truth_pos["store_id"], truth_pos["sku_id"], strict=True))

    all_cands: list[EngineCandidate] = []
    for sid in dev_stores:
        u, oh, op, rec = store_data[sid]
        dem = estimate_store_demand(
            dates=list(dates),
            sku_ids=list(sku_ids),
            store_format=store_formats.get(sid, "Market"),
            units_sold=u,
            on_hand=oh,
            on_promo=op,
            recorded=rec,
            chain_signals=chain_signals,
            config=cfg_prod,
        )
        fctx = build_store_feature_context(
            dates=dates,
            sku_ids=sku_ids,
            units_sold=u,
            on_hand=oh,
            recorded=rec,
            on_promo=op,
            chain_signals=chain_signals,
            sku_categories=sku_categories,
            config=cfg_prod,
            log_disabled=False,
        )
        closed = detect_closed_store_days(
            units_sold=u, recorded=rec, min_skus=cfg_prod.closed_day_min_skus
        )
        state = init_filter_state(sku_ids, config=cfg_prod)
        cooldown_until: dict[str, date] = {}

        for d_idx, td in enumerate(dates):
            if td in emit_dates:
                suppressed = {k for k, until_d in cooldown_until.items() if td <= until_d}
                day_cands = select_morning_candidates(
                    store_id=sid,
                    target_date=td,
                    state_before_day=state,
                    expected_demand=dem.expected_demand[:, d_idx],
                    abstain=dem.abstain[:, d_idx],
                    expected_lost_units=None,
                    feature_context=fctx,
                    day_idx=d_idx,
                    suppressed_skus=suppressed,
                    config=cfg_prod,
                    official_slot_fill=False,
                )
                all_cands.extend(day_cands)
                # Verified-clean feedback: non-positive flags enter `recheck_days` cooldown
                for c in day_cands:
                    if (td.isoformat(), sid, c.sku_id) not in pos_keys:
                        cooldown_until[c.sku_id] = td + timedelta(days=recheck_days)

            step = step_filter_day(
                state,
                current_date=td,
                units_sold=u[:, d_idx],
                on_hand=oh[:, d_idx],
                recorded=rec[:, d_idx],
                expected_demand=dem.expected_demand[:, d_idx],
                dispersion=dem.dispersion[:, d_idx],
                abstain=dem.abstain[:, d_idx],
                config=cfg_prod,
                is_closed_store_day=bool(closed[d_idx]),
            )
            state = step.state

    df_prod = _candidates_to_df(all_cands)
    metric_prod = summarize_predictions_with_ci(
        f"product (recheck_days={recheck_days})",
        df_prod,
        truth_df,
        config=cfg_prod,
    )
    behav_prod = measure_list_behaviour(df_prod, truth_df)
    return metric_prod, behav_prod
