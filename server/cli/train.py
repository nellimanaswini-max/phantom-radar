"""Deterministic gated training CLI for the Prompt 9B learned re-ranker (`make train`)."""

from __future__ import annotations

import argparse
import csv
import json
import time
from collections import defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

import duckdb
import numpy as np
import pandas as pd
from app.settings import resolve_r1_data_dir
from engine.config import EngineConfig
from engine.demand import (
    ChainSignalAccumulator,
    detect_closed_store_days,
    estimate_store_demand,
)
from engine.evaluation.backtest import summarize_predictions_with_ci
from engine.evaluation.splits import build_stratified_store_folds
from engine.features import build_store_feature_context
from engine.filter import init_filter_state, step_filter_day
from engine.learned import (
    FEATURE_NAMES,
    TYPE_LABELS,
    DayCandidateBatch,
    HolidayEntry,
    LearnedModelBundle,
    SkuMetaFeatures,
    StoreMetaFeatures,
    build_calibration_table,
    build_category_vocabs,
    build_day_candidate_features,
    fit_platt_calibrator,
    parse_sku_meta_map,
    parse_store_meta_map,
    precompute_store_learned_context,
    train_lightgbm_models,
)
from numpy.typing import NDArray

from cli._r1_io import (
    load_master_metadata as _load_master_metadata,
)
from cli._r1_io import (
    load_store_arrays as _load_store_arrays,
)

TYPE_TO_INT: dict[str, int] = {lbl: idx for idx, lbl in enumerate(TYPE_LABELS)}


def load_learned_static_metadata(
    data_dir: Path,
    *,
    use_sample: bool,
) -> tuple[
    dict[str, SkuMetaFeatures],
    dict[str, StoreMetaFeatures],
    dict[str, str],
    dict[str, int],
    dict[str, int],
    tuple[HolidayEntry, ...],
]:
    """Load SKU, store, and holiday metadata cleanly from `data_dir` without ID features."""
    sku_file = data_dir / ("skus_sample.csv" if use_sample else "sku_master.csv")
    sku_rows: list[dict[str, str]] = []
    if sku_file.is_file():
        with sku_file.open("r", encoding="utf-8", newline="") as handle:
            sku_rows = list(csv.DictReader(handle))

    cat_vocab, sub_vocab = build_category_vocabs(sku_rows)
    sku_meta_map = parse_sku_meta_map(
        sku_rows,
        category_vocab=cat_vocab,
        sub_category_vocab=sub_vocab,
    )

    store_file = data_dir / ("stores_sample.csv" if use_sample else "store_master.csv")
    store_rows: list[dict[str, str]] = []
    if store_file.is_file():
        with store_file.open("r", encoding="utf-8", newline="") as handle:
            store_rows = list(csv.DictReader(handle))
    store_meta_map = parse_store_meta_map(store_rows)

    label_splits: dict[str, str] = {}
    for row in store_rows:
        sid = str(row.get("store_id", "")).strip()
        if sid:
            label_splits[sid] = str(row.get("label_split") or "dev_labelled").strip()

    hol_file = data_dir / "holiday_calendar.csv"
    holidays: list[HolidayEntry] = []
    if hol_file.is_file():
        with hol_file.open("r", encoding="utf-8", newline="") as handle:
            for row in csv.DictReader(handle):
                raw_d = str(row.get("date") or "").strip()
                if not raw_d:
                    continue
                holidays.append(
                    HolidayEntry(
                        holiday_date=date.fromisoformat(raw_d),
                        scope=str(row.get("scope") or "national").strip(),
                        date_certainty=str(row.get("date_certainty") or "fixed").strip(),
                    )
                )

    return sku_meta_map, store_meta_map, label_splits, cat_vocab, sub_vocab, tuple(holidays)


def _extract_dev_batches(
    *,
    dev_stores: Sequence[str],
    all_stores: Sequence[str],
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
    sku_categories: Mapping[str, str],
    sku_meta_map: Mapping[str, SkuMetaFeatures],
    store_meta_map: Mapping[str, StoreMetaFeatures],
    holidays: Sequence[HolidayEntry],
    emit_dates: frozenset[date],
    pool_size: int,
    config: EngineConfig,
) -> list[DayCandidateBatch]:
    acc = ChainSignalAccumulator(dates=list(dates), sku_ids=list(sku_ids), config=config)
    for sid in all_stores:
        u, oh, _op, rec = store_data[sid]
        acc.add_store(
            store_format=store_formats.get(sid, "Market"),
            units_sold=u,
            on_hand=oh,
            recorded=rec,
        )
    chain_signals = acc.build()

    batches: list[DayCandidateBatch] = []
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
            config=config,
        )
        fctx = build_store_feature_context(
            dates=dates,
            sku_ids=sku_ids,
            units_sold=u,
            on_hand=oh,
            recorded=rec,
            on_promo=op,
            chain_signals=chain_signals,
            sku_categories=sku_categories if sku_categories else None,
            config=config,
            log_disabled=False,
        )
        lctx = precompute_store_learned_context(
            dates=dates,
            sku_ids=sku_ids,
            units_sold=u,
            on_hand=oh,
            recorded=rec,
            on_promo=op,
            sku_meta_map=sku_meta_map,
            store_meta=store_meta_map.get(sid),
            config=config,
        )
        closed = detect_closed_store_days(
            units_sold=u, recorded=rec, min_skus=config.closed_day_min_skus
        )
        state = init_filter_state(sku_ids, config=config)
        for d_idx, td in enumerate(dates):
            if td in emit_dates:
                batches.append(
                    build_day_candidate_features(
                        store_id=sid,
                        target_date=td,
                        day_idx=d_idx,
                        state_before_day=state,
                        demand_estimate=dem,
                        feature_context=fctx,
                        learned_context=lctx,
                        holidays=holidays,
                        on_promo_target_day=op[:, d_idx],
                        pool_size=pool_size,
                        config=config,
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
                config=config,
                is_closed_store_day=bool(closed[d_idx]),
            )
            state = step.state
    return batches


def _batch_targets(
    batch: DayCandidateBatch,
    truth_lookup: Mapping[tuple[date, str, str], str],
) -> tuple[NDArray[np.int64], NDArray[np.int64]]:
    n = len(batch.sku_ids)
    y_rank = np.zeros(n, dtype=np.int64)
    y_type = np.full(n, -1, dtype=np.int64)
    for i, kid in enumerate(batch.sku_ids):
        lbl = truth_lookup.get((batch.target_date, batch.store_id, kid))
        if lbl in ("phantom", "misplaced"):
            y_rank[i] = 1
            y_type[i] = TYPE_TO_INT[lbl]
        elif lbl == "delisted":
            y_rank[i] = 0
            y_type[i] = TYPE_TO_INT[lbl]
    return y_rank, y_type


def _compute_pool_positive_recall(
    batches: Sequence[DayCandidateBatch],
    truth_df: pd.DataFrame,
) -> tuple[float, int, int]:
    pos_df = truth_df[truth_df["label_type"].isin(["phantom", "misplaced"])]
    if pos_df.empty:
        return 1.0, 0, 0
    cand_keys = {(b.target_date.isoformat(), b.store_id, kid) for b in batches for kid in b.sku_ids}
    covered = sum(
        1
        for d, s, k in zip(pos_df["date"], pos_df["store_id"], pos_df["sku_id"], strict=True)
        if (str(d), str(s), str(k)) in cand_keys
    )
    total = len(pos_df)
    return covered / max(1, total), covered, total


def _render_validation_md(rep: dict[str, Any]) -> str:
    gate = rep["gate"]
    lines = [
        "# Learned Re-Ranker Validation & Gate Report",
        "",
        f"- **Dataset:** `{rep['dataset_name']}`",
        f"- **Training Time:** `{rep['training_time_sec']:.2f}s`",
        f"- **Candidate Pool Size:** `{rep['pool_size_used']}` "
        f"(recall in pool: `{rep['pool_positive_recall']:.4f}`, "
        f"{rep['pool_positive_hits']}/{rep['pool_positive_total']}; "
        f"initial top-{rep['initial_pool_size']} recall: "
        f"`{rep['initial_pool_positive_recall']:.4f}`)",
        f"- **Split Design:** 5-fold format-stratified store CV (`train < {rep['cutoff_date']}` "
        f"on train stores; evaluate held-out stores on `>= {rep['cutoff_date']}`)",
        f"- **Gate Decision:** `ranker={gate['selected_ranker']}` "
        f"(`adopted={gate['adopted']}`, reason: {gate['decision_reason']})",
        "",
        "## Held-Out Stores Comparison (Identical Store-Days, 95% Cluster Bootstrap CI)",
        "",
        "| Ranker | `precision@20` [95% CI] | Row Recall | Episode Recall | Delisted Share | "
        "Type Accuracy |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for m in (rep["rules_heldout"], rep["learned_heldout"]):
        ta = "N/A" if m["type_accuracy"] is None else f"{m['type_accuracy']:.4f}"
        ci_s = f"{m['precision_at_20']:.4f} [{m['ci_low']:.4f}, {m['ci_high']:.4f}]"
        lines.append(
            f"| {m['name']} | {ci_s} | {m['row_recall']:.4f} | "
            f"{m['episode_recall']:.4f} | {m['share_of_flags_on_delisted']:.4f} | {ta} |"
        )

    lines.extend(
        [
            "",
            "## Per-Format Held-Out Comparison",
            "",
            "| Format | Rules `p@20` | Learned `p@20` | Delta |",
            "|---|---:|---:|---:|",
        ]
    )
    for row in rep["per_format_comparison"]:
        lines.append(
            f"| {row['format']} | {row['rules_p20']:.4f} | "
            f"{row['learned_p20']:.4f} | {row['delta']:+.4f} |"
        )

    lines.extend(
        [
            "",
            (
                "## Out-of-Fold Probability Calibration "
                "(`estimated hit chance (calibrated on dev stores)`)"
            ),
            "",
            "| Decile | Rows | Mean Predicted Prob | Empirical Hit Rate |",
            "|---|---:|---:|---:|",
        ]
    )
    for b in rep["calibration_table"]:
        lines.append(
            f"| {b['bin_index']} | {b['count']} | "
            f"{b['mean_calibrated_prob']:.4f} | {b['empirical_hit_rate']:.4f} |"
        )
    return "\n".join(lines) + "\n"


def _append_train_evidence(evidence_path: Path, rep: dict[str, Any]) -> None:
    gate = rep["gate"]
    r_h = rep["rules_heldout"]
    l_h = rep["learned_heldout"]
    status_tag = (
        "ADOPTED `ranker=learned`" if gate["adopted"] else "KEPT `ranker=rules` (`tried, no gain`)"
    )
    lines = [
        "",
        f"## Learned Re-Ranker Gate (Prompt 9B) — {rep['generated_at_utc']}",
        "",
        (
            f"- **Dataset:** `{rep['dataset_name']}` "
            f"(dev stores only, `date <= {rep['label_cutoff_date']}`)"
        ),
        "- **Command:** `uv run python -m cli.train`",
        f"- **Result:** {status_tag} ({gate['decision_reason']})",
        (
            f"- **Held-Out Rules `p@20` [95% CI]:** `{r_h['precision_at_20']:.4f} "
            f"[{r_h['ci_low']:.4f}, {r_h['ci_high']:.4f}]`"
        ),
        (
            f"- **Held-Out Learned `p@20` [95% CI]:** `{l_h['precision_at_20']:.4f} "
            f"[{l_h['ci_low']:.4f}, {l_h['ci_high']:.4f}]` "
            f"(pool recall `{rep['pool_positive_recall']:.4f}` @ top {rep['pool_size_used']})"
        ),
    ]
    block = "\n".join(lines) + "\n"
    if not evidence_path.is_file():
        evidence_path.write_text(
            "# Phantom Radar — Empirical Evidence Log\n" + block, encoding="utf-8"
        )
    else:
        existing = evidence_path.read_text(encoding="utf-8")
        evidence_path.write_text(existing.rstrip() + "\n" + block, encoding="utf-8")


def run_train(
    *,
    data_dir: Path | None = None,
    use_sample: bool = False,
    as_of_date: date | None = None,
    model_out_path: Path | None = None,
    report_out_dir: Path | None = None,
    write_docs: bool | None = None,
    shuffle_labels_seed: int | None = None,
    config: EngineConfig | None = None,
) -> tuple[Path, dict[str, Any]]:
    """Train deterministic LightGBM ranker & type model on `dev_labelled` stores only."""
    t0 = time.perf_counter()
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
    resolved_model_path = (
        model_out_path
        if model_out_path is not None
        else (repo_root / "models" / cfg.learned_model_filename)
    )
    resolved_reports = report_out_dir if report_out_dir is not None else (repo_root / "reports")
    resolved_reports.mkdir(parents=True, exist_ok=True)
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
        raise FileNotFoundError(f"Missing observation file: {obs_path}")
    if not truth_path.is_file():
        raise FileNotFoundError(f"Missing dev truth file: {truth_path}")

    store_formats, sku_categories = _load_master_metadata(resolved_data, use_sample=use_sample)
    sku_meta_map, store_meta_map, label_splits, cat_vocab, sub_vocab, holidays = (
        load_learned_static_metadata(resolved_data, use_sample=use_sample)
    )

    max_dev_end = date.fromisoformat(cfg.official_dev_end)
    label_cutoff = (
        min(as_of_date - timedelta(days=1), max_dev_end) if as_of_date is not None else max_dev_end
    )

    raw_truth_df: pd.DataFrame = pd.read_csv(truth_path, dtype=str, keep_default_na=False)
    raw_truth_df["date"] = pd.to_datetime(raw_truth_df["date"]).dt.strftime("%Y-%m-%d")
    truth_df: pd.DataFrame = pd.DataFrame(
        raw_truth_df.loc[raw_truth_df["date"] <= label_cutoff.isoformat()].copy()
    )
    if not truth_df.empty:
        max_truth_date = date.fromisoformat(str(truth_df["date"].max()))
        label_cutoff = min(label_cutoff, max_truth_date)

    # Safety assertion (T9): never permit test_hidden store IDs in training truth
    hidden_stores = {s for s, sp in label_splits.items() if sp != "dev_labelled"}
    truth_stores = {str(s) for s in truth_df["store_id"]}
    if not truth_df.empty and hidden_stores:
        leaked = truth_stores & hidden_stores
        if leaked:
            raise ValueError(f"Hidden test stores found in training labels: {sorted(leaked)}")

    dev_stores = sorted(
        s for s, sp in label_splits.items() if sp == "dev_labelled" and s in store_formats
    )
    if not dev_stores:
        dev_stores = sorted(truth_stores)
    if truth_df.empty or not dev_stores:
        raise ValueError("Cannot train learned ranker: no dev-labelled truth rows found.")

    con = duckdb.connect(":memory:")
    try:
        rel = (
            con.read_csv(str(obs_path), header=True)
            if use_sample
            else con.read_parquet(str(obs_path))
        )
        if as_of_date is not None:
            rel.filter(f"CAST(date AS DATE) <= DATE '{as_of_date.isoformat()}'").create_view(
                "obs_raw"
            )
        else:
            rel.filter(f"CAST(date AS DATE) <= DATE '{max_dev_end.isoformat()}'").create_view(
                "obs_raw"
            )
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
            min(date.fromisoformat(str(d)) for d in truth_df["date"])
            if (use_sample and not truth_df.empty)
            else date.fromisoformat(cfg.official_dev_start)
        )
        emit_dates = frozenset(
            d
            for d in full_dates
            if dev_start <= d <= label_cutoff and (d - timedelta(days=1)) in obs_date_set
        )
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
            store_data[sid] = _load_store_arrays(
                con, sid, dates_d64, skus_arr, has_on_hand_eod=has_on_hand_eod
            )
    finally:
        con.close()

    # T1: Extract top-K candidates and verify >= 90% recall of positives inside pool
    initial_pool_size = cfg.learned_candidate_pool_size
    pool_size = initial_pool_size
    batches = _extract_dev_batches(
        dev_stores=dev_stores,
        all_stores=all_stores,
        dates=full_dates,
        sku_ids=sku_ids,
        store_data=store_data,
        store_formats=store_formats,
        sku_categories=sku_categories,
        sku_meta_map=sku_meta_map,
        store_meta_map=store_meta_map,
        holidays=holidays,
        emit_dates=emit_dates,
        pool_size=pool_size,
        config=cfg,
    )
    pool_recall, pool_hits, pool_total = _compute_pool_positive_recall(batches, truth_df)
    initial_pool_recall = pool_recall
    if pool_recall < cfg.learned_min_pool_recall and pool_size < len(sku_ids):
        pool_size = min(len(sku_ids), max(400, pool_size * 2))
        batches = _extract_dev_batches(
            dev_stores=dev_stores,
            all_stores=all_stores,
            dates=full_dates,
            sku_ids=sku_ids,
            store_data=store_data,
            store_formats=store_formats,
            sku_categories=sku_categories,
            sku_meta_map=sku_meta_map,
            store_meta_map=store_meta_map,
            holidays=holidays,
            emit_dates=emit_dates,
            pool_size=pool_size,
            config=cfg,
        )
        pool_recall, pool_hits, pool_total = _compute_pool_positive_recall(batches, truth_df)

    # Optionally shuffle truth labels (sanity test T9)
    if shuffle_labels_seed is not None and not truth_df.empty:
        rng = np.random.default_rng(shuffle_labels_seed)
        shuffled_skus = rng.permutation(sku_ids)
        sku_remap = dict(zip(sku_ids, shuffled_skus, strict=True))
        truth_df = pd.DataFrame(truth_df.copy())
        truth_df["sku_id"] = [sku_remap.get(str(x), str(x)) for x in truth_df["sku_id"]]

    truth_lookup: dict[tuple[date, str, str], str] = {
        (date.fromisoformat(str(d)), str(s), str(k)): str(lbl)
        for d, s, k, lbl in zip(
            truth_df["date"],
            truth_df["store_id"],
            truth_df["sku_id"],
            truth_df["label_type"],
            strict=True,
        )
    }

    batch_targets: list[tuple[NDArray[np.int64], NDArray[np.int64]]] = [
        _batch_targets(b, truth_lookup) for b in batches
    ]

    # T5: Store-grouped 5-fold validation
    # (train < cutoff on train_stores, eval on held-out stores >= cutoff)
    dev_formats = {sid: store_formats.get(sid, "Market") for sid in dev_stores}
    folds = build_stratified_store_folds(dev_formats, config=cfg)

    all_emit_sorted = sorted(emit_dates)
    cfg_cutoff = date.fromisoformat(cfg.learned_cutoff_date)
    if (
        use_sample
        or not all_emit_sorted
        or cfg_cutoff <= all_emit_sorted[0]
        or cfg_cutoff > all_emit_sorted[-1]
    ):
        cutoff_date = (
            all_emit_sorted[max(1, int(len(all_emit_sorted) * 0.6))]
            if all_emit_sorted
            else label_cutoff
        )
    else:
        cutoff_date = cfg_cutoff
    inner_val_start = cutoff_date - timedelta(days=cfg.learned_inner_val_days)

    oof_margins_list: list[NDArray[np.float64]] = []
    oof_y_list: list[NDArray[np.int64]] = []
    oof_batches_meta: list[tuple[DayCandidateBatch, NDArray[np.float64], NDArray[np.float64]]] = []
    rules_heldout_rows: list[dict[str, Any]] = []
    heldout_store_dates: set[tuple[str, str]] = set()

    for fold in folds:
        tr_store_set = set(fold.train_stores)
        ev_store_set = set(fold.eval_stores)

        tr_x_parts, tr_yr_parts, tr_yt_parts = [], [], []
        va_x_parts, va_yr_parts, va_yt_parts = [], [], []
        eval_indices: list[int] = []

        for idx_b, batch in enumerate(batches):
            yr, yt = batch_targets[idx_b]
            if batch.store_id in tr_store_set and batch.target_date < cutoff_date:
                if batch.target_date >= inner_val_start:
                    va_x_parts.append(batch.features)
                    va_yr_parts.append(yr)
                    va_yt_parts.append(yt)
                else:
                    tr_x_parts.append(batch.features)
                    tr_yr_parts.append(yr)
                    tr_yt_parts.append(yt)
            elif batch.store_id in ev_store_set and batch.target_date >= cutoff_date:
                eval_indices.append(idx_b)

        if not tr_x_parts or not eval_indices:
            continue

        x_tr = np.vstack(tr_x_parts)
        yr_tr = np.concatenate(tr_yr_parts)
        yt_tr = np.concatenate(tr_yt_parts)
        x_va = np.vstack(va_x_parts) if va_x_parts else np.empty((0, len(FEATURE_NAMES)))
        yr_va = np.concatenate(va_yr_parts) if va_yr_parts else np.empty(0, dtype=np.int64)
        yt_va = np.concatenate(va_yt_parts) if va_yt_parts else np.empty(0, dtype=np.int64)

        r_str, t_str, _ri, _ti = train_lightgbm_models(
            x_train=x_tr,
            y_rank_train=yr_tr,
            y_type_train=yt_tr,
            x_val=x_va,
            y_rank_val=yr_va,
            y_type_val=yt_va,
            config=cfg,
        )
        fold_bundle = LearnedModelBundle(
            ranker_model_str=r_str,
            type_model_str=t_str,
            calibrator=fit_platt_calibrator(np.empty(0), np.empty(0, dtype=np.int64)),
            feature_names=FEATURE_NAMES,
            category_vocab=cat_vocab,
            sub_category_vocab=sub_vocab,
            metadata={"fold_id": fold.fold_id},
        )

        for idx_b in eval_indices:
            batch = batches[idx_b]
            yr, _yt = batch_targets[idx_b]
            _cal_p, raw_m, type_p = fold_bundle.predict_calibrated_scores(batch.features)
            oof_margins_list.append(raw_m)
            oof_y_list.append(yr)
            oof_batches_meta.append((batch, raw_m, type_p))
            heldout_store_dates.add((batch.target_date.isoformat(), batch.store_id))

            for i in range(min(cfg.max_per_store_day, len(batch.sku_ids))):
                rules_heldout_rows.append(
                    {
                        "date": batch.target_date.isoformat(),
                        "store_id": batch.store_id,
                        "sku_id": batch.sku_ids[i],
                        "rank": i + 1,
                        "confidence": batch.rule_scores[i],
                        "reason": "rules",
                        "predicted_type": batch.rule_predicted_types[i],
                    }
                )

    oof_margins_all = (
        np.concatenate(oof_margins_list) if oof_margins_list else np.empty(0, dtype=np.float64)
    )
    oof_y_all = np.concatenate(oof_y_list) if oof_y_list else np.empty(0, dtype=np.int64)
    calibrator = fit_platt_calibrator(oof_margins_all, oof_y_all)
    oof_cal_probs = calibrator.predict(oof_margins_all)
    cal_table = build_calibration_table(oof_cal_probs, oof_y_all, n_bins=10)

    # Construct OOF learned top-20 predictions using calibrated scores
    learned_heldout_rows: list[dict[str, Any]] = []
    oof_bundle_stub = LearnedModelBundle(
        ranker_model_str="",
        type_model_str="",
        calibrator=calibrator,
        feature_names=FEATURE_NAMES,
        category_vocab=cat_vocab,
        sub_category_vocab=sub_vocab,
        metadata={},
    )
    for batch, raw_m, type_p in oof_batches_meta:
        cal_p = oof_bundle_stub.calibrator.predict(raw_m)
        order = sorted(
            range(len(batch.sku_ids)),
            key=lambda i: (
                -float(cal_p[i]),
                -float(raw_m[i]),
                -float(batch.expected_lost_units[i]),
                -int(batch.silent_days[i]),
                batch.sku_ids[i],
            ),
        )[: cfg.max_per_store_day]
        for rnk, i in enumerate(order, start=1):
            tp = type_p[i]
            max_tp = float(np.max(tp))
            if max_tp >= cfg.learned_type_confidence_min and (
                float(cal_p[i]) >= cfg.filter_min_score_threshold
                or float(tp[2]) >= cfg.learned_type_confidence_min
            ):
                ptype = TYPE_LABELS[int(np.argmax(tp))]
            else:
                ptype = batch.rule_predicted_types[i]
            learned_heldout_rows.append(
                {
                    "date": batch.target_date.isoformat(),
                    "store_id": batch.store_id,
                    "sku_id": batch.sku_ids[i],
                    "rank": rnk,
                    "confidence": round(min(1.0, max(0.0, float(cal_p[i]))), 4),
                    "reason": "learned",
                    "predicted_type": ptype,
                }
            )

    held_truth_df: pd.DataFrame = pd.DataFrame(
        truth_df.loc[
            truth_df.set_index(["date", "store_id"]).index.isin(heldout_store_dates)
        ].copy()
    )
    rules_df: pd.DataFrame = pd.DataFrame(rules_heldout_rows)
    learned_df: pd.DataFrame = pd.DataFrame(learned_heldout_rows)

    rules_m = summarize_predictions_with_ci("Rules (Prompt 8)", rules_df, held_truth_df, config=cfg)
    learned_m = summarize_predictions_with_ci(
        "Learned (LightGBM + Platt)", learned_df, held_truth_df, config=cfg
    )

    per_format_comp: list[dict[str, Any]] = []
    worst_format_drop = 0.0
    fmt_groups: dict[str, list[str]] = defaultdict(list)
    for sid in sorted({str(s) for s in held_truth_df["store_id"]}):
        fmt_groups[store_formats.get(sid, "Unknown")].append(sid)
    for fmt_name, sids in sorted(fmt_groups.items()):
        tf: pd.DataFrame = pd.DataFrame(held_truth_df.loc[held_truth_df["store_id"].isin(sids)])
        rf: pd.DataFrame = (
            pd.DataFrame(rules_df.loc[rules_df["store_id"].isin(sids)])
            if not rules_df.empty
            else rules_df
        )
        lf: pd.DataFrame = (
            pd.DataFrame(learned_df.loc[learned_df["store_id"].isin(sids)])
            if not learned_df.empty
            else learned_df
        )
        rm_f = summarize_predictions_with_ci(fmt_name, rf, tf, config=cfg)
        lm_f = summarize_predictions_with_ci(fmt_name, lf, tf, config=cfg)
        delta_f = round(lm_f.precision_at_20 - rm_f.precision_at_20, 6)
        worst_format_drop = min(worst_format_drop, delta_f)
        per_format_comp.append(
            {
                "format": fmt_name,
                "rules_p20": rm_f.precision_at_20,
                "learned_p20": lm_f.precision_at_20,
                "delta": delta_f,
            }
        )

    diff = round(learned_m.precision_at_20 - rules_m.precision_at_20, 6)
    half_ci = round(0.5 * (learned_m.ci_high - learned_m.ci_low), 6)
    gate_thresh = max(0.01, half_ci)
    adopted = bool(diff >= gate_thresh and worst_format_drop >= -0.01)
    selected_ranker = "learned" if adopted else "rules"
    decision_reason = (
        f"diff={diff:+.4f} >= max(0.01, half_ci={half_ci:.4f})={gate_thresh:.4f} "
        f"and worst_format_delta={worst_format_drop:+.4f} >= -0.01"
        if adopted
        else f"diff={diff:+.4f} < max(0.01, half_ci={half_ci:.4f})={gate_thresh:.4f} "
        f"or worst_format_delta={worst_format_drop:+.4f} < -0.01"
    )

    # T7: Train final bundle deterministically on all dev_labelled stores <= label_cutoff
    final_val_start = label_cutoff - timedelta(days=cfg.learned_inner_val_days)
    f_tr_x, f_tr_yr, f_tr_yt = [], [], []
    f_va_x, f_va_yr, f_va_yt = [], [], []
    for idx_b, batch in enumerate(batches):
        yr, yt = batch_targets[idx_b]
        if batch.target_date >= final_val_start and len(batches) > 10:
            f_va_x.append(batch.features)
            f_va_yr.append(yr)
            f_va_yt.append(yt)
        else:
            f_tr_x.append(batch.features)
            f_tr_yr.append(yr)
            f_tr_yt.append(yt)

    x_ftr = np.vstack(f_tr_x) if f_tr_x else np.empty((0, len(FEATURE_NAMES)))
    if len(x_ftr) == 0:
        raise ValueError("Cannot train learned ranker: candidate training batch is empty.")
    yr_ftr = np.concatenate(f_tr_yr) if f_tr_yr else np.empty(0, dtype=np.int64)
    yt_ftr = np.concatenate(f_tr_yt) if f_tr_yt else np.empty(0, dtype=np.int64)
    x_fva = np.vstack(f_va_x) if f_va_x else np.empty((0, len(FEATURE_NAMES)))
    yr_fva = np.concatenate(f_va_yr) if f_va_yr else np.empty(0, dtype=np.int64)
    yt_fva = np.concatenate(f_va_yt) if f_va_yt else np.empty(0, dtype=np.int64)

    r_final_str, t_final_str, best_r_iter, best_t_iter = train_lightgbm_models(
        x_train=x_ftr,
        y_rank_train=yr_ftr,
        y_type_train=yt_ftr,
        x_val=x_fva,
        y_rank_val=yr_fva,
        y_type_val=yt_fva,
        config=cfg,
    )
    elapsed = time.perf_counter() - t0
    final_bundle = LearnedModelBundle(
        ranker_model_str=r_final_str,
        type_model_str=t_final_str,
        calibrator=calibrator,
        feature_names=FEATURE_NAMES,
        category_vocab=cat_vocab,
        sub_category_vocab=sub_vocab,
        metadata={
            "dataset_name": "synthetic CI sample"
            if use_sample
            else "R1 official synthetic pack, dev labels",
            "label_cutoff_date": label_cutoff.isoformat(),
            "initial_pool_size": initial_pool_size,
            "initial_pool_positive_recall": round(initial_pool_recall, 6),
            "pool_size_used": pool_size,
            "best_rank_iter": best_r_iter,
            "best_type_iter": best_t_iter,
            "learned_seed": cfg.learned_seed,
            "adopted": adopted,
            "training_time_sec": round(elapsed, 2),
        },
    )
    resolved_model_path.parent.mkdir(parents=True, exist_ok=True)
    resolved_model_path.write_text(final_bundle.to_json_str(), encoding="utf-8")

    validation_report: dict[str, Any] = {
        "dataset_name": "synthetic CI sample"
        if use_sample
        else "R1 official synthetic pack, dev labels",
        "generated_at_utc": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "training_time_sec": round(elapsed, 2),
        "label_cutoff_date": label_cutoff.isoformat(),
        "cutoff_date": cutoff_date.isoformat(),
        "initial_pool_size": initial_pool_size,
        "initial_pool_positive_recall": round(initial_pool_recall, 6),
        "pool_size_used": pool_size,
        "pool_positive_recall": round(pool_recall, 6),
        "pool_positive_hits": pool_hits,
        "pool_positive_total": pool_total,
        "hyperparameters": {
            "n_estimators": cfg.learned_n_estimators,
            "learning_rate": cfg.learned_learning_rate,
            "num_leaves": cfg.learned_num_leaves,
            "max_depth": cfg.learned_max_depth,
            "min_child_samples": cfg.learned_min_child_samples,
            "early_stopping_rounds": cfg.learned_early_stopping_rounds,
            "class_weight": None,
            "seed": cfg.learned_seed,
            "best_rank_iter_final": best_r_iter,
            "best_type_iter_final": best_t_iter,
        },
        "rules_heldout": rules_m.__dict__,
        "learned_heldout": learned_m.__dict__,
        "per_format_comparison": per_format_comp,
        "calibration_table": [b.__dict__ for b in cal_table],
        "gate": {
            "diff": diff,
            "half_ci_width": half_ci,
            "threshold": gate_thresh,
            "worst_format_drop": worst_format_drop,
            "adopted": adopted,
            "selected_ranker": selected_ranker,
            "decision_reason": decision_reason,
        },
    }
    val_json = resolved_reports / "learned_ranker_validation.json"
    val_md = resolved_reports / "learned_ranker_validation.md"
    val_json.write_text(json.dumps(validation_report, indent=2), encoding="utf-8")
    val_md.write_text(_render_validation_md(validation_report), encoding="utf-8")

    if should_write_docs:
        _append_train_evidence(repo_root / "docs" / "EVIDENCE.md", validation_report)

    return resolved_model_path, validation_report


def main() -> int:
    """CLI entrypoint for `make train`."""
    parser = argparse.ArgumentParser(
        description="Train gated deterministic LightGBM re-ranker on public dev labels."
    )
    parser.add_argument("--sample", action="store_true", help="Run on committed synthetic sample.")
    parser.add_argument("--data-dir", type=Path, default=None, help="Override data directory.")
    parser.add_argument("--as-of", type=str, default=None, help="Optional YYYY-MM-DD as-of cutoff.")
    parser.add_argument("--model-out", type=Path, default=None, help="Override output model path.")
    args = parser.parse_args()

    cutoff = date.fromisoformat(args.as_of) if args.as_of else None
    model_path, rep = run_train(
        data_dir=args.data_dir,
        use_sample=bool(args.sample),
        as_of_date=cutoff,
        model_out_path=args.model_out,
    )
    gate = rep["gate"]
    r_h = rep["rules_heldout"]
    l_h = rep["learned_heldout"]
    print(f"Dataset: {rep['dataset_name']} | Training time: {rep['training_time_sec']:.2f}s")
    print(
        f"Top-{rep['pool_size_used']} candidate pool positive recall: "
        f"{rep['pool_positive_recall']:.4f} "
        f"({rep['pool_positive_hits']}/{rep['pool_positive_total']})"
    )
    print(
        f"Held-out Rules   p@20: {r_h['precision_at_20']:.4f} "
        f"[{r_h['ci_low']:.4f}, {r_h['ci_high']:.4f}]"
    )
    print(
        f"Held-out Learned p@20: {l_h['precision_at_20']:.4f} "
        f"[{l_h['ci_low']:.4f}, {l_h['ci_high']:.4f}]"
    )
    print(
        f"Gate decision: ranker={gate['selected_ranker']} "
        f"(adopted={gate['adopted']}; {gate['decision_reason']})"
    )
    print(f"Saved model bundle: {model_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
