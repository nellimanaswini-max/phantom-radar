"""Standalone CLI (`make submit`) reading raw/sample files straight to official CSVs.

Zero database, web server, or network dependencies (Prompt 7R T5-T7).
"""

from __future__ import annotations

import argparse
import csv
import subprocess
import sys
import tempfile
from collections import defaultdict
from dataclasses import dataclass, replace
from datetime import date, timedelta
from pathlib import Path

import duckdb
import numpy as np
import yaml
from app.settings import resolve_r1_data_dir
from engine.config import EngineConfig
from engine.demand import ChainSignalAccumulator
from engine.evaluation.local_scorer import (
    EvaluationResult,
    evaluate_csv_files,
)
from engine.learned import (
    HolidayEntry,
    LearnedModelBundle,
    SkuMetaFeatures,
    StoreMetaFeatures,
)
from engine.pipeline import EngineCandidate, run_store_pipeline
from engine.systemic import (
    SystemicSignalAccumulator,
    collect_store_morning_systemic_inputs,
)
from engine.typology import to_official_predicted_type

from cli._r1_io import (
    load_master_metadata as _load_master_metadata,
)
from cli._r1_io import (
    load_sku_margins as _load_sku_margins,
)
from cli._r1_io import (
    load_store_arrays as _load_store_arrays,
)

CSV_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


@dataclass(frozen=True)
class SubmissionColumn:
    """One configured export column mapping internal candidate field -> CSV header."""

    field: str
    header: str


@dataclass(frozen=True)
class SubmissionFormat:
    """Submission export schema loaded from `server/config/submission_format.yaml`."""

    status: str
    max_per_store_day: int
    date_format: str
    neutralize_reason_only: bool
    columns: tuple[SubmissionColumn, ...]


def load_submission_format(path: Path | None = None) -> SubmissionFormat:
    """Load `server/config/submission_format.yaml`."""
    config_path = (
        path
        if path is not None
        else Path(__file__).resolve().parents[1] / "config" / "submission_format.yaml"
    )
    raw = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    cols = tuple(
        SubmissionColumn(field=str(item["field"]), header=str(item["header"]))
        for item in raw["columns"]
    )
    return SubmissionFormat(
        status=str(raw.get("status", "verified")),
        max_per_store_day=int(raw.get("max_per_store_day", 20)),
        date_format=str(raw.get("date_format", "%Y-%m-%d")),
        neutralize_reason_only=bool(raw.get("neutralize_reason_only", True)),
        columns=cols,
    )


def _neutralize_csv_reason(value: str) -> str:
    stripped = value.lstrip(" ")
    if stripped and stripped.startswith(CSV_FORMULA_PREFIXES):
        return "'" + value
    return value


def export_submission_csv(
    candidates: list[EngineCandidate],
    output_path: Path,
    fmt: SubmissionFormat,
) -> int:
    """Write ranked candidates (`<= max_per_store_day`) to official CSV.

    CSV formula neutralisation applies strictly to `reason` only, never to IDs.
    """
    grouped: dict[tuple[date, str], list[EngineCandidate]] = defaultdict(list)
    for cand in candidates:
        grouped[(cand.candidate_date, cand.store_id)].append(cand)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    total_written = 0
    with output_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow([col.header for col in fmt.columns])

        for (day, _store_id), items in sorted(grouped.items()):
            # Preserve exact pipeline slot ordering by rank ascending (unique SKUs)
            seen_skus: set[str] = set()
            ordered: list[EngineCandidate] = []
            for item in sorted(items, key=lambda c: (c.rank, -c.score, c.sku_id)):
                if item.sku_id in seen_skus:
                    continue
                seen_skus.add(item.sku_id)
                ordered.append(item)
                if len(ordered) >= fmt.max_per_store_day:
                    break

            for rank_num, cand in enumerate(ordered, start=1):
                official_type = to_official_predicted_type(
                    cand.predicted_type or cand.candidate_type
                )
                conf_clamped = min(1.0, max(0.0, float(cand.score)))
                field_values: dict[str, str] = {
                    "date": day.strftime(fmt.date_format),
                    "store_id": cand.store_id,
                    "sku_id": cand.sku_id,
                    "rank": str(rank_num),
                    "confidence": f"{conf_clamped:.4f}",
                    "reason": _neutralize_csv_reason(cand.reason),
                    "predicted_type": official_type,
                    "type": cand.candidate_type,
                }
                writer.writerow([field_values[col.field] for col in fmt.columns])
                total_written += 1
    return total_written


def _read_obs_max_date(resolved_data: Path, *, use_sample: bool) -> date | None:
    obs_path = (
        resolved_data / "observations_sample.csv"
        if use_sample
        else resolved_data / "daily_sales_inventory.parquet"
    )
    if not obs_path.is_file():
        return None
    con = duckdb.connect(":memory:")
    try:
        rel = (
            con.read_csv(str(obs_path), header=True)
            if use_sample
            else con.read_parquet(str(obs_path))
        )
        rows = rel.aggregate("MAX(CAST(date AS DATE))").limit(1).fetchall()
        return rows[0][0] if rows and isinstance(rows[0][0], date) else None
    finally:
        con.close()


def _has_trainable_truth(
    data_dir: Path,
    *,
    use_sample: bool,
    as_of_date: date | None,
    cfg: EngineConfig,
) -> bool:
    """Return True iff `data_dir` contains >= 1 usable dev-labelled truth row for training."""
    truth_file = data_dir / ("truth_sample.csv" if use_sample else "dev_truth.csv")
    if not truth_file.is_file():
        return False

    store_file = data_dir / ("stores_sample.csv" if use_sample else "store_master.csv")
    hidden_stores: set[str] = set()
    if store_file.is_file():
        with store_file.open("r", encoding="utf-8", newline="") as sh:
            for row in csv.DictReader(sh):
                sid = str(row.get("store_id") or "").strip()
                split_val = str(row.get("label_split") or "dev_labelled").strip()
                if sid and split_val != "dev_labelled":
                    hidden_stores.add(sid)

    max_dev_end = date.fromisoformat(cfg.official_dev_end)
    cutoff = (
        min(as_of_date - timedelta(days=1), max_dev_end) if as_of_date is not None else max_dev_end
    )
    cutoff_str = cutoff.isoformat()
    with truth_file.open("r", encoding="utf-8", newline="") as th:
        for row in csv.DictReader(th):
            r_date = str(row.get("date") or "").strip()
            r_store = str(row.get("store_id") or "").strip()
            if r_date and r_date[:10] <= cutoff_str and r_store not in hidden_stores:
                return True
    return False


def run_submit(
    *,
    data_dir: Path | None = None,
    samples_dir: Path | None = None,
    out_dir: Path | None = None,
    test_output_path: Path | None = None,
    dev_output_path: Path | None = None,
    raw_root: Path | None = None,
    use_sample: bool = False,
    as_of_date: date | None = None,
    format_path: Path | None = None,
    run_official_eval: bool = True,
    model_path: Path | None = None,
    config: EngineConfig | None = None,
) -> tuple[int, int, EvaluationResult | None, str]:
    """Generate official test + dev prediction CSVs directly from files (no DB/network)."""
    repo_root = Path(__file__).resolve().parents[2]
    cfg_base = config if config is not None else EngineConfig()
    # Official submission export: fill up to 20 positive-stock slots and avoid target-day row promo
    cfg = replace(
        cfg_base,
        official_slot_fill=True,
        use_target_day_promo=False,
    )
    fmt = load_submission_format(format_path)
    resolved_samples = samples_dir if samples_dir is not None else repo_root / "data" / "samples"
    resolved_data = (
        data_dir
        if data_dir is not None
        else (resolved_samples if use_sample else resolve_r1_data_dir())
    )
    if (
        not use_sample
        and data_dir is not None
        and not (resolved_data / "daily_sales_inventory.parquet").is_file()
        and (resolved_data / "data" / "daily_sales_inventory.parquet").is_file()
    ):
        resolved_data = resolved_data / "data"
    resolved_raw_root = (
        raw_root
        if raw_root is not None
        else (resolved_data.parent if data_dir is not None else resolve_r1_data_dir().parent)
    )
    out_test = (
        test_output_path
        if test_output_path is not None
        else (
            out_dir / ("submission_sample.csv" if use_sample else "R1_predictions.csv")
            if out_dir is not None
            else (
                repo_root / "reports" / "submission_sample.csv"
                if use_sample
                else repo_root / "submission" / "R1_predictions.csv"
            )
        )
    )
    out_dev = (
        dev_output_path
        if dev_output_path is not None
        else repo_root / "reports" / "R1_predictions_dev.csv"
    )

    store_formats, sku_categories = _load_master_metadata(resolved_data, use_sample=use_sample)
    sku_margins = _load_sku_margins(resolved_data, use_sample=use_sample)

    learned_bundle: LearnedModelBundle | None = None
    sku_meta_map: dict[str, SkuMetaFeatures] | None = None
    store_meta_map: dict[str, StoreMetaFeatures] | None = None
    holidays: tuple[HolidayEntry, ...] = ()
    if cfg.ranker == "learned":
        from cli.train import load_learned_static_metadata, run_train

        sku_meta_map, store_meta_map, _ls, _cv, _sv, holidays = load_learned_static_metadata(
            resolved_data, use_sample=use_sample
        )
        trainable = _has_trainable_truth(
            resolved_data,
            use_sample=use_sample,
            as_of_date=as_of_date,
            cfg=cfg,
        )
        default_model = (
            model_path
            if model_path is not None
            else (
                repo_root
                / "models"
                / (
                    f"sample_{cfg.learned_model_filename}"
                    if use_sample
                    else cfg.learned_model_filename
                )
            )
        )
        effective_as_of = as_of_date
        if effective_as_of is None and default_model.is_file():
            obs_max = _read_obs_max_date(resolved_data, use_sample=use_sample)
            max_dev_end = date.fromisoformat(cfg.official_dev_end)
            if obs_max is not None and obs_max <= max_dev_end:
                cached_meta = LearnedModelBundle.from_json_str(
                    default_model.read_text(encoding="utf-8")
                ).metadata
                cached_cutoff = str(cached_meta.get("label_cutoff_date") or "")
                if cached_cutoff > (obs_max - timedelta(days=1)).isoformat():
                    effective_as_of = obs_max

        if model_path is not None and model_path.is_file():
            learned_bundle = LearnedModelBundle.from_json_str(
                model_path.read_text(encoding="utf-8")
            )
        elif effective_as_of is not None:
            if trainable:
                with tempfile.TemporaryDirectory() as tmp_m:
                    as_of_model, _rep = run_train(
                        data_dir=resolved_data,
                        use_sample=use_sample,
                        as_of_date=effective_as_of,
                        model_out_path=Path(tmp_m) / cfg.learned_model_filename,
                        report_out_dir=Path(tmp_m),
                        write_docs=False,
                        config=cfg,
                    )
                    learned_bundle = LearnedModelBundle.from_json_str(
                        as_of_model.read_text(encoding="utf-8")
                    )
        elif default_model.is_file() and (data_dir is None or trainable):
            learned_bundle = LearnedModelBundle.from_json_str(
                default_model.read_text(encoding="utf-8")
            )
        elif trainable:
            if use_sample or data_dir is not None:
                with tempfile.TemporaryDirectory() as tmp_rep:
                    run_train(
                        data_dir=resolved_data,
                        use_sample=use_sample,
                        model_out_path=default_model,
                        report_out_dir=Path(tmp_rep),
                        write_docs=False,
                        config=cfg,
                    )
            else:
                run_train(
                    data_dir=resolved_data,
                    use_sample=False,
                    model_out_path=default_model,
                    write_docs=False,
                    config=cfg,
                )
            learned_bundle = LearnedModelBundle.from_json_str(
                default_model.read_text(encoding="utf-8")
            )

    con = duckdb.connect(":memory:")
    try:
        if use_sample:
            src_file = resolved_data / "observations_sample.csv"
            if not src_file.is_file():
                raise FileNotFoundError(f"Sample observations missing: {src_file}")
            rel = con.read_csv(str(src_file), header=True)
            has_on_hand_eod = "on_hand_eod" in rel.columns
        else:
            pq_file = resolved_data / "daily_sales_inventory.parquet"
            if not pq_file.is_file():
                raise FileNotFoundError(f"Main R1 parquet missing: {pq_file}")
            rel = con.read_parquet(str(pq_file))
            has_on_hand_eod = "on_hand_eod" in rel.columns

        if as_of_date is not None:
            rel.filter(f"CAST(date AS DATE) <= DATE '{as_of_date.isoformat()}'").create_view(
                "obs_raw"
            )
        else:
            rel.create_view("obs_raw")

        store_rows = con.execute(
            "SELECT DISTINCT store_id FROM obs_raw ORDER BY store_id"
        ).fetchall()
        store_ids = [str(r[0]) for r in store_rows]
        date_rows = con.execute(
            "SELECT DISTINCT CAST(date AS DATE) AS d FROM obs_raw ORDER BY d"
        ).fetchall()
        obs_dates: list[date] = [r[0] for r in date_rows]
        sku_rows = con.execute("SELECT DISTINCT sku_id FROM obs_raw ORDER BY sku_id").fetchall()
        sku_ids = [str(r[0]) for r in sku_rows]

        if not obs_dates or not store_ids or not sku_ids:
            return 0, 0, None, "Empty observation table; nothing exported."

        obs_date_set = set(obs_dates)
        # Include trailing morning horizon day (max_obs_date + 1) whose D-1 is in obs_dates (T6)
        full_dates = list(obs_dates)
        next_morning = obs_dates[-1] + timedelta(days=1)
        if next_morning not in obs_date_set:
            full_dates.append(next_morning)

        dates_d64 = np.array([d.isoformat() for d in full_dates], dtype="datetime64[D]")
        skus_arr = np.array(sku_ids, dtype=str)

        if use_sample:
            # CI smoke mode: emit predictions across all sample dates where D-1 exists
            emit_dates = frozenset(d for d in full_dates if (d - timedelta(days=1)) in obs_date_set)
            dev_start = min(emit_dates) if emit_dates else obs_dates[0]
            dev_end = max(emit_dates) if emit_dates else obs_dates[-1]
            test_dates: frozenset[date] = emit_dates
            dev_dates: frozenset[date] = emit_dates
        else:
            dev_start = date.fromisoformat(cfg.official_dev_start)
            dev_end = date.fromisoformat(cfg.official_dev_end)
            test_start = date.fromisoformat(cfg.official_test_start)
            test_end = date.fromisoformat(cfg.official_test_end)
            # Only emit window dates D where D-1 exists in obs_dates (as-of invariant T6/T10)
            dev_dates = frozenset(
                d
                for d in full_dates
                if dev_start <= d <= dev_end and (d - timedelta(days=1)) in obs_date_set
            )
            test_dates = frozenset(
                d
                for d in full_dates
                if test_start <= d <= test_end and (d - timedelta(days=1)) in obs_date_set
            )
            emit_dates = dev_dates | test_dates

        # Pass 1: accumulate chain-wide causal signals strictly from obs_dates (< horizon)
        accumulator = ChainSignalAccumulator(dates=full_dates, sku_ids=sku_ids, config=cfg)
        for sid in store_ids:
            u_sold, on_h, _on_p, rec = _load_store_arrays(
                con,
                sid,
                dates_d64,
                skus_arr,
                has_on_hand_eod=has_on_hand_eod,
            )
            accumulator.add_store(
                store_format=store_formats.get(sid, "Market"),
                units_sold=u_sold,
                on_hand=on_h,
                recorded=rec,
            )
        chain_signals = accumulator.build()

        systemic_by_date = None
        if cfg.systemic_router_enabled:
            sys_acc = SystemicSignalAccumulator(dates=full_dates, sku_ids=sku_ids, config=cfg)
            for sid in store_ids:
                u_sold, on_h, on_p, rec = _load_store_arrays(
                    con,
                    sid,
                    dates_d64,
                    skus_arr,
                    has_on_hand_eod=has_on_hand_eod,
                )
                post_b, sil_b, oh_b, lost_b, elig_b = collect_store_morning_systemic_inputs(
                    dates=full_dates,
                    sku_ids=sku_ids,
                    store_format=store_formats.get(sid, "Market"),
                    units_sold=u_sold,
                    on_hand=on_h,
                    recorded=rec,
                    on_promo=on_p,
                    chain_signals=chain_signals,
                    config=cfg,
                )
                sys_acc.add_store(
                    store_id=sid,
                    recorded=rec,
                    units_sold=u_sold,
                    on_hand=on_h,
                    posterior_before_day=post_b,
                    silent_days_before_day=sil_b,
                    last_on_hand_before_day=oh_b,
                    expected_lost_before_day=lost_b,
                    eligible_mask=elig_b,
                )
            systemic_by_date = sys_acc.build().systemic_skus_by_date

        # Pass 2: run pure causal detection store-by-store and collect dev + test candidates
        test_cands: list[EngineCandidate] = []
        dev_cands: list[EngineCandidate] = []
        dev_decoys_in_top_20 = 0
        test_decoys_in_top_20 = 0
        for idx_s, sid in enumerate(store_ids):
            u_sold, on_h, on_p, rec = _load_store_arrays(
                con,
                sid,
                dates_d64,
                skus_arr,
                has_on_hand_eod=has_on_hand_eod,
            )
            res = run_store_pipeline(
                store_id=sid,
                dates=full_dates,
                sku_ids=sku_ids,
                units_sold=u_sold,
                on_hand=on_h,
                recorded=rec,
                on_promo=on_p,
                store_format=store_formats.get(sid, "Market"),
                chain_signals=chain_signals,
                sku_categories=sku_categories if sku_categories else None,
                sku_margins=sku_margins if sku_margins else None,
                config=cfg,
                log_disabled_features=(idx_s == 0),
                official_slot_fill=True,
                emit_dates=emit_dates,
                systemic_skus_by_date=systemic_by_date,
                learned_bundle=learned_bundle,
                sku_meta_map=sku_meta_map,
                store_meta=store_meta_map.get(sid) if store_meta_map is not None else None,
                holidays=holidays,
            )
            for c in res.candidates:
                if c.candidate_date in test_dates:
                    test_cands.append(c)
                    if c.is_decoy:
                        test_decoys_in_top_20 += 1
                if not use_sample and c.candidate_date in dev_dates:
                    dev_cands.append(c)
                    if c.is_decoy:
                        dev_decoys_in_top_20 += 1
    finally:
        con.close()

    test_rows_written = 0
    if use_sample or test_output_path is not None or test_dates:
        test_rows_written = export_submission_csv(test_cands, out_test, fmt)
    dev_rows_written = 0
    if not use_sample and (dev_output_path is not None or dev_dates):
        dev_rows_written = export_submission_csv(dev_cands, out_dev, fmt)

    if use_sample:
        truth_csv = resolved_samples / "truth_sample.csv"
        eval_res = (
            evaluate_csv_files(
                submission_path_str=str(out_test),
                truth_path_str=str(truth_csv),
                source_label="synthetic",
            )
            if run_official_eval and truth_csv.is_file()
            else None
        )
        summary = (
            f"[local_scorer (synthetic)] precision@20={eval_res.precision_at_k:.4f} "
            f"row_recall={eval_res.recall:.4f} episode_recall={eval_res.episode_recall:.4f} "
            f"delisted_share={eval_res.share_of_flags_on_delisted:.4f}"
            if eval_res is not None
            else "No sample truth found."
        )
        return test_rows_written, 0, eval_res, summary

    dev_truth_csv = resolved_data / "dev_truth.csv"
    official_eval = resolved_raw_root / "evaluate.py"
    if not official_eval.is_file():
        official_eval = repo_root / "data" / "raw" / "evaluate.py"

    eval_res = (
        evaluate_csv_files(
            submission_path_str=str(out_dev),
            truth_path_str=str(dev_truth_csv),
            source_label="real",
        )
        if dev_rows_written > 0 and dev_truth_csv.is_file()
        else None
    )

    scorer_msg = ""
    if (
        run_official_eval
        and dev_rows_written > 0
        and official_eval.is_file()
        and dev_truth_csv.is_file()
    ):
        score_json = repo_root / "reports" / "r1_dev_score.json"
        proc = subprocess.run(  # noqa: S603
            [
                sys.executable,
                str(official_eval),
                "--submission",
                str(out_dev),
                "--truth",
                str(dev_truth_csv),
                "--out",
                str(score_json),
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        if proc.returncode != 0:
            raise RuntimeError(
                f"Official evaluate.py failed ({proc.returncode}): {proc.stdout}\n{proc.stderr}"
            )
        scorer_msg = (
            f"{proc.stdout.strip()} | decoys_in_top_20(dev={dev_decoys_in_top_20}, "
            f"test={test_decoys_in_top_20})"
        ).strip()
    elif eval_res is not None:
        scorer_msg = (
            f"[local_scorer] precision@20={eval_res.precision_at_k:.4f} "
            f"row_recall={eval_res.recall:.4f} | "
            f"decoys_in_top_20(dev={dev_decoys_in_top_20}, test={test_decoys_in_top_20})"
        )

    return test_rows_written, dev_rows_written, eval_res, scorer_msg


def main() -> int:
    """CLI entrypoint for `make submit` and `make submit-sample`."""
    parser = argparse.ArgumentParser(
        description="Build R1 test and dev prediction CSVs straight from data files."
    )
    parser.add_argument(
        "--sample",
        action="store_true",
        help="Run CI-safe export and local_scorer check on committed synthetic sample.",
    )
    parser.add_argument(
        "--data-dir",
        type=Path,
        default=None,
        help="Optional directory containing main R1 parquet + masters (supports as-of folders).",
    )
    parser.add_argument(
        "--out-dir",
        type=Path,
        default=None,
        help="Optional output directory where R1_predictions.csv is written.",
    )
    parser.add_argument(
        "--as-of",
        type=str,
        default=None,
        help="Optional ISO YYYY-MM-DD cutoff simulating an earlier-ending dataset.",
    )
    parser.add_argument(
        "--no-eval",
        action="store_true",
        help="Skip invoking official evaluate.py after generating CSVs.",
    )
    args = parser.parse_args()

    cutoff = date.fromisoformat(args.as_of) if args.as_of else None
    test_rows, dev_rows, _eval_res, scorer_msg = run_submit(
        data_dir=args.data_dir,
        out_dir=args.out_dir,
        use_sample=bool(args.sample),
        as_of_date=cutoff,
        run_official_eval=not bool(args.no_eval),
    )
    print(f"Wrote {test_rows:,} test rows; {dev_rows:,} dev rows.")
    if scorer_msg:
        print(scorer_msg)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
